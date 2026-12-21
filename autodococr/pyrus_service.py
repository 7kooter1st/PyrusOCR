"""Fetch the configured task, recognize attachments and prepare/apply updates."""
import io
import math
import threading
from .contracts import FieldState, PipelineError
from .pyrus_mapping import FillMode, plan_updates, walk_fields

PDF_LOCK = threading.Lock()  # PDFium does not permit concurrent calls.


def document_pages(data, max_pages=20, max_pixels=40_000_000):
    if not data.startswith(b'%PDF'):
        yield data
        return
    import pypdfium2 as pdfium
    # Render one page at a time and release native resources before yielding.
    with PDF_LOCK:
        try:
            pdf = pdfium.PdfDocument(data)
        except Exception:
            raise PipelineError('invalid_pdf', 'PDF повреждён или защищён паролем', 415) from None
        try:
            page_count = len(pdf)
            if not 0 < page_count <= max_pages:
                raise PipelineError('pdf_page_limit', 'Превышено число страниц PDF', 413)
        except Exception:
            pdf.close()
            raise
    try:
        for index in range(page_count):
            with PDF_LOCK:
                page = pdf[index]
                try:
                    width, height = page.get_size()
                    if width <= 0 or height <= 0:
                        raise PipelineError('invalid_pdf', 'Некорректный размер страницы', 415)
                    scale = 200 / 72
                    if math.ceil(width * scale) * math.ceil(height * scale) > max_pixels:
                        raise PipelineError('image_too_large', 'Превышен размер страницы PDF', 413)
                    bitmap = page.render(scale=scale)
                    try:
                        image = bitmap.to_pil()
                        try:
                            out = io.BytesIO()
                            image.save(out, format='PNG')
                            rendered = out.getvalue()
                        finally:
                            image.close()
                    finally:
                        bitmap.close()
                finally:
                    page.close()
            yield rendered
    except PipelineError:
        raise
    except Exception:
        raise PipelineError('invalid_pdf', 'Не удалось прочитать PDF', 415) from None
    finally:
        with PDF_LOCK:
            pdf.close()


def selected_attachments(task, config):
    found = {}
    for field, _ in walk_fields(task.get('fields', [])):
        if field.get('type') != 'file':
            continue
        code = field.get('code') or field.get('info', {}).get('code')
        if code not in config.attachment_codes and field.get('name') not in config.attachment_names:
            continue
        for attachment in field.get('value') or []:
            if isinstance(attachment, dict) and isinstance(attachment.get('id'), int):
                found[attachment['id']] = attachment
    if len(found) > config.max_attachments:
        raise PipelineError('attachment_limit', 'Превышено число вложений', 413)
    return list(found.values())


class PyrusService:
    def __init__(self, client, pipeline, mapping=None):
        self.client, self.pipeline, self.mapping = client, pipeline, mapping

    def process(self, mode='preview', *, attachment_id=None, form_id=None, fill_mode: FillMode = "fill_empty"):
        if mode not in {'preview', 'apply'}:
            raise PipelineError('invalid_mode', 'Режим должен быть preview или apply', 422)
        task = self.client.get_task()
        if form_id is not None and task['form_id'] != form_id:
            raise PipelineError('form_mismatch', 'Форма задачи изменилась', 422)
        form = self.client.get_form(task['form_id'])
        attachments = selected_attachments(task, self.client.config)
        if attachment_id is not None:
            attachments = [a for a in attachments if a['id'] == attachment_id]
            if not attachments:
                raise PipelineError('attachment_not_found', 'Вложение отсутствует в поле задачи', 422)
        documents, files, errors = [], [], []
        for attachment in attachments:
            file_report = {'attachment_id': attachment['id']}
            files.append(file_report)
            try:
                data = self.client.download(attachment['id'])
                if data.startswith(b'%PDF'):
                    response = self.pipeline.run_pages(document_pages(data))
                else:
                    response = self.pipeline.run(data)
                kind = response.document_type.value
                fields = {}
                if response.document is not None and response.status != 'rejected':
                    fields = {key: value for key, value in response.document.model_dump().items()
                              if value is not None and response.document_field_status[key].status == FieldState.extracted}
                file_report.update(document_type=kind, status=response.status,
                                   issues=[i.code for i in response.issues],
                                   result=response.model_dump(mode="json"))
                if kind != 'unknown':
                    documents.append({'document_type': kind, 'fields': fields,
                                      'attachment_id': attachment['id']})
                else:
                    errors.append({'attachment_id': attachment['id'], 'code': 'unsupported_document'})
            except PipelineError as exc:
                errors.append({'attachment_id': attachment['id'], 'code': exc.code})
        if mode == 'apply':
            # Refresh immediately before writing: fields may have changed during OCR.
            original_form = task['form_id']
            task = self.client.get_task()
            remaining = {a['id'] for a in selected_attachments(task, self.client.config)}
            if any(a['id'] not in remaining for a in attachments):
                raise PipelineError('attachment_changed', 'Вложение удалено до записи', 422)
            if task['form_id'] != original_form:
                raise PipelineError('form_mismatch', 'Форма задачи изменилась', 422)
            if attachment_id is not None and not any(
                    a['id'] == attachment_id for a in selected_attachments(task, self.client.config)):
                raise PipelineError('attachment_changed', 'Вложение удалено до записи', 422)
            form = self.client.get_form(task['form_id'])
        result = plan_updates(task, form, documents, self.mapping, fill_mode=fill_mode)
        result.update(mode=mode, fill_mode=fill_mode, files=files, errors=errors)
        if not attachments:
            result['errors'].append({'code': 'no_recognition_attachments'})
        # A partial download/OCR run cannot hide an unread conflict in another file.
        if mode == 'apply' and (errors or result['conflicts']):
            result['apply_blocked'] = True
        elif mode == 'apply' and result['combined_request']['json']['field_updates']:
            reply = self.client.update_fields(result['combined_request']['json'])
            result['write_performed'] = True
            if isinstance(reply, dict) and isinstance(reply.get('comment'), dict):
                result['comment_id'] = reply['comment'].get('id')
        return result
