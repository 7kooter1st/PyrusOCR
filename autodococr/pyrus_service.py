"""Fetch the configured task, recognize attachments and prepare/apply updates."""
import io
import math
import threading
import time
from .orientation import page_trace
from .identity import separate
from .contracts import FieldState, PipelineError
from .pyrus_mapping import FillMode, plan_updates, walk_fields

PDF_LOCK = threading.Lock()  # PDFium does not permit concurrent calls.


def document_pages(data, max_pages=20, max_pixels=40_000_000, *, recover=False):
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
        total = 0
        for index in range(page_count):
            try:
                with PDF_LOCK:
                    page = pdf[index]
                    try:
                        width, height = page.get_size()
                        if width <= 0 or height <= 0:
                            raise PipelineError('invalid_pdf', 'Некорректный размер страницы', 415)
                        scale = 200 / 72
                        if math.ceil(width * scale) * math.ceil(height * scale) > max_pixels:
                            raise PipelineError('image_too_large', 'Превышен размер страницы PDF', 413)
                        total += math.ceil(width * scale) * math.ceil(height * scale)
                        if total > 100_000_000:
                            raise PipelineError("document_too_large", "Превышен размер документа", 413)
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
            except Exception as exc:
                error = exc if isinstance(exc, PipelineError) else PipelineError("invalid_pdf_page", "Ошибка страницы", 415)
                if not recover:
                    raise error from None
                rendered = error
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


def read_attachment(pipeline, data, report, documents, errors):
    pages = report["pages"]
    for number, raw in enumerate(document_pages(data, recover=True), 1):
        source = dict(attachment_id=report["attachment_id"], page=number)
        page = dict(**source, rotation_clockwise=None, extracted_count=0, issues=[],
                    status="failed", document_type="unknown")
        pages.append(page)
        started = time.perf_counter()
        token = page_trace.set(page)
        try:
            if isinstance(raw, PipelineError):
                raise raw
            response = pipeline.run(raw)
            kind = response.document_type.value
            page.update(document_type=kind, status=response.status,
                        issues=[i.code for i in response.issues],
                        result=response.model_dump(mode="json"))
            if kind == "unknown" or response.status == "rejected":
                raise PipelineError("unsupported_document", "Не определён тип страницы")
            fields = {key: value for key, value in response.document.model_dump().items()
                      if value is not None and response.document_field_status[key].status == FieldState.extracted}
            page["extracted_count"] = len(fields)
            if fields:
                page["document_index"] = len(documents)
                documents.append(dict(**source, document_type=kind, fields=fields))
            else:
                page["issues"].append("no_extracted_fields")
        except PipelineError as exc:
            page["error"] = {"code": exc.code}
            errors.append(dict(**source, code=exc.code))
        except Exception:
            # Do not expose document data from third-party decoder exceptions.
            page.update(status="failed", error={"code": "page_processing_failed"})
            errors.append(dict(**source, code="page_processing_failed"))
        finally:
            page_trace.reset(token)
            page["duration_ms"] = round((time.perf_counter() - started) * 1000, 3)
    if len(pages) == 1:
        report.update(pages[0])
    else:
        kinds = {p["document_type"] for p in pages if p["extracted_count"]}
        report.update(document_type=next(iter(kinds)) if len(kinds) == 1 else "mixed" if kinds else "unknown",
                      status="processed" if all(p["status"] == "processed" for p in pages) else "partial",
                      issues=list(dict.fromkeys(i for p in pages for i in p["issues"])),
                      extracted_count=sum(p["extracted_count"] for p in pages))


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
            file_report = {'attachment_id': attachment['id'], 'pages': []}
            files.append(file_report)
            try:
                data = self.client.download(attachment['id'])
                read_attachment(self.pipeline, data, file_report, documents, errors)
            except PipelineError as exc:
                file_report.update(status="failed", error={"code": exc.code})
                errors.append({"attachment_id": attachment["id"], "code": exc.code})
        try:
            return self.finish(task, form, attachments, documents, files, errors, mode, fill_mode)
        except PipelineError as exc:
            # Preserve the OCR report for async jobs even if refresh or POST fails.
            exc.report = dict(files=files, errors=errors + [{"code": exc.code}], mode=mode,
                              fill_mode=fill_mode, write_performed=None)
            raise

    def finish(self, task, form, attachments, documents, files, errors, mode, fill_mode):
        if mode == 'apply':
            # Refresh immediately before writing: fields may have changed during OCR.
            original_form = task['form_id']
            task = self.client.get_task()
            remaining = {a['id'] for a in selected_attachments(task, self.client.config)}
            if any(a['id'] not in remaining for a in attachments):
                raise PipelineError('attachment_changed', 'Вложение удалено до записи', 422)
            if task['form_id'] != original_form:
                raise PipelineError('form_mismatch', 'Форма задачи изменилась', 422)
            form = self.client.get_form(task['form_id'])
        excluded, conflicts = separate(documents)
        candidates = [doc if i not in excluded else {**doc, "fields": {}}
                      for i, doc in enumerate(documents)]
        result = plan_updates(task, form, candidates, self.mapping, fill_mode=fill_mode)
        result["conflicts"].extend(conflicts)
        result.update(mode=mode, fill_mode=fill_mode, files=files, errors=errors)
        if not attachments:
            result['errors'].append({'code': 'no_recognition_attachments'})
        updates = result["combined_request"]["json"]["field_updates"]
        result["partial"] = bool(errors or result["conflicts"] or any(
            not p["extracted_count"] for f in files for p in f["pages"]))
        if mode == "apply" and not updates and (errors or result["conflicts"] or not documents):
            result["apply_blocked"] = True
        if mode == "apply" and updates:
            reply = self.client.update_fields(result['combined_request']['json'])
            result['write_performed'] = True
            if isinstance(reply, dict) and isinstance(reply.get('comment'), dict):
                result['comment_id'] = reply['comment'].get('id')
        return result
