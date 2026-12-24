"""Bounded recognition, reconciliation and response formation."""
import threading
import time
import uuid
from .adapters import BackendError
from .classifier import classify
from .contracts import DocumentType, FieldInfo, FieldState, Issue, Options, PipelineError, Response
from .extraction import extract
from .images import ImagePreprocessor
from .masks import DOCUMENT_FIELDS, DOCUMENT_MODELS, FIELDS, VehicleMask
from .normalization import normalize
from .validation import validate_relations
from .adapters import OCRResult
from .images import PreparedImage

class Pipeline:
    def __init__(self, backends, *, max_attempts=2, verify_required=False,
                 preprocessor=None, acquire_timeout=1):
        if not backends:
            raise ValueError("At least one backend is required")
        if max_attempts < 1:
            raise ValueError("max_attempts must be positive")
        self.backends = list(backends)
        self.max_attempts = max_attempts
        self.verify_required = verify_required
        self.preprocessor = preprocessor or ImagePreprocessor()
        self.acquire_timeout = acquire_timeout
        self._lock = threading.Lock()

    def run(self, data, options=None):
        options = options or Options()
        image = self.preprocessor.prepare(data)
        if not self._lock.acquire(timeout=self.acquire_timeout):
            raise PipelineError("busy", "Модуль занят, повторите запрос позже", 503)
        try:
            return self._run(image, options)
        finally:
            self._lock.release()

    def run_pages(self, pages):
        """Classify a whole attachment, including continuation pages without headings."""
        prepared, total_pixels = [], 0
        for page in pages:
            image = self.preprocessor.prepare(page)
            total_pixels += image.width * image.height
            if total_pixels > 100_000_000:
                raise PipelineError('document_too_large', 'Превышен суммарный размер страниц', 413)
            prepared.append(image)
        if not prepared:
            raise PipelineError('empty_file', 'Файл пустой', 400)
        class PagedBackend:
            def __init__(self, backend):
                self.backend, self.name = backend, backend.name

            def recognize(self, _):
                results = [self.backend.recognize(image.data) for image in prepared]
                types = {classify(result) for result in results} - {'unknown'}
                if len(types) > 1:
                    raise PipelineError('mixed_document_pdf', 'В одном вложении обнаружены разные типы документов; разделите файл', 422)
                if any(r.direct and classify(r) == "unknown" for r in results):
                    raise PipelineError("unsupported_document", "Не определён тип страницы PDF", 422)
                return OCRResult(pages=tuple(results), document_type=next(iter(types), None),
                                 structuring_failed=any(r.structuring_failed for r in results))
        combined = PreparedImage(b'', prepared[0].width, prepared[0].height,
                                 list(dict.fromkeys(w for image in prepared for w in image.warnings)))
        if not self._lock.acquire(timeout=self.acquire_timeout):
            raise PipelineError('busy', 'Модуль занят, повторите запрос позже', 503)
        try:
            return self._run(combined, Options(), [PagedBackend(b) for b in self.backends])
        finally:
            self._lock.release()

    def _run(self, image, options, backends=None):
        started = time.perf_counter()
        attempts, issues = [], [Issue(code=w, message="Предупреждение о качестве снимка") for w in image.warnings]
        vehicle_observed, document_observed = {}, {}
        vehicle_values = {k: None for k in FIELDS}
        vehicle_info = {k: FieldInfo() for k in FIELDS}
        doc_type, doc_values, doc_info = "unknown", {}, {}
        successful = 0
        type_conflict = False
        for backend in (backends or self.backends)[:self.max_attempts]:
            attempts.append(backend.name)
            try:
                if options.document_type and getattr(backend, "direct", False):
                    result = backend.recognize(image.data, hint=options.document_type)
                else:
                    result = backend.recognize(image.data)
            except BackendError:
                issues.append(Issue(code="backend_failed", message="Ошибка модели " + backend.name))
                continue
            successful += 1
            if result.structuring_failed:
                issues.append(Issue(code="structuring_failed", message=
                    "Модель не смогла структурировать OCR-текст; использован обычный разбор"))
            detected = classify(result, options.document_type)
            if detected == "unknown":
                issues.append(Issue(code="unclassified_attempt", message="Тип документа не определён"))
                continue
            if doc_type != "unknown" and detected != doc_type:
                type_conflict = True
                break
            doc_type = detected
            extracted = extract(result, doc_type)
            for key, raw_values in extracted.vehicle.items():
                vehicle_observed.setdefault(key, []).extend((raw, backend.name) for raw in raw_values)
            for key, raw_values in extracted.document.items():
                document_observed.setdefault(key, []).extend((raw, backend.name) for raw in raw_values)
            vehicle_values, vehicle_info = reconcile(FIELDS, vehicle_observed)
            assemble_description(vehicle_values, vehicle_info)
            mapping = DOCUMENT_FIELDS[doc_type]
            doc_values, doc_info = reconcile(mapping, document_observed, mapping)
            validate_relations(vehicle_values, vehicle_info)
            # Keep document and common masks consistent after cross-field validation.
            for key, common in mapping.items():
                if common and vehicle_info[common].status in {FieldState.invalid, FieldState.conflict}:
                    doc_values[key] = None
                    doc_info[key] = vehicle_info[common].model_copy()
            missing = [k for k in options.required_fields if vehicle_values[k] is None]
            problems = any(i.status in {FieldState.invalid, FieldState.conflict, FieldState.unreadable}
                           for i in [*vehicle_info.values(), *doc_info.values()])
            enough = any(v is not None for v in [*vehicle_values.values(), *doc_values.values()])
            needs_verification = self.verify_required and bool(options.required_fields) and len(attempts) < 2
            if enough and not missing and not problems and not needs_verification:
                break
        if successful == 0:
            raise PipelineError("recognition_unavailable", "Все попытки распознавания завершились ошибкой", 503)
        if type_conflict:
            doc_type, doc_values, doc_info = "unknown", {}, {}
            vehicle_values = {k: None for k in FIELDS}
            vehicle_info = {k: FieldInfo(status=FieldState.conflict, reason="document_type_conflict") for k in FIELDS}
            issues.append(Issue(code="document_type_conflict", message="Модели определили разные типы документа"))
        if doc_type == "unknown" and not type_conflict:
            issues.append(Issue(code="unsupported_document", message="Поддерживаемый тип документа не определён"))
        missing = [k for k in options.required_fields if vehicle_values[k] is None]
        supported = doc_type != "unknown"
        requirements_met = supported and not missing
        if self.verify_required and options.required_fields:
            # Verification needs two successful, classified passes, not just two attempts.
            classified_count = len({source for observations in vehicle_observed.values() for _, source in observations})
            if classified_count < 2:
                requirements_met = False
                issues.append(Issue(code="verification_incomplete", message="Перепроверка обязательных полей не выполнена"))
            for key in options.required_fields:
                sources = {source for raw, source in vehicle_observed.get(key, [])
                           if normalize(key, raw)[1] == FieldState.extracted}
                if len(sources) < 2:
                    requirements_met = False
                    issues.append(Issue(code="field_unverified", field=key, message="Нет второго чтения обязательного поля"))
        for key, info in vehicle_info.items():
            if info.status in {FieldState.invalid, FieldState.conflict, FieldState.unreadable}:
                issues.append(Issue(code=info.reason or info.status.value, field=key,
                                    message="Поле не принято: " + key))
        for key in missing:
            issues.append(Issue(code="required_field_missing", field=key, message="Обязательное поле не получено"))
        has_values = any(v is not None for v in [*vehicle_values.values(), *doc_values.values()])
        unresolved = any(i.status in {FieldState.invalid, FieldState.conflict, FieldState.unreadable}
                         for i in [*vehicle_info.values(), *doc_info.values()])
        status = "rejected" if not supported else ("partial" if not requirements_met or unresolved or not has_values else "processed")
        document = DOCUMENT_MODELS[doc_type](**doc_values) if supported else None
        return Response(request_id=str(uuid.uuid4()), status=status,
            document_type=DocumentType(doc_type), requirements_met=requirements_met,
            missing_required_fields=missing, vehicle=VehicleMask(**vehicle_values), document=document,
            field_status=vehicle_info, document_field_status=doc_info, issues=issues,
            attempts=attempts, duration_ms=round((time.perf_counter() - started) * 1000, 3))

def reconcile(keys, observed, mapping=None):
    values, infos = {}, {}
    for key in keys:
        field = mapping[key] if mapping and mapping[key] else key
        readings = [(raw, source, *normalize(field, raw)) for raw, source in observed.get(key, [])]
        accepted = [(raw, source, value, state, reason) for raw, source, value, state, reason in readings
                    if state in {FieldState.extracted, FieldState.not_present}]
        unique = {value for _, _, value, _, _ in accepted}
        values[key] = None
        if len(unique) > 1:
            infos[key] = FieldInfo(status=FieldState.conflict, reason="recognition_conflict")
        elif accepted:
            raw, source, value, state, reason = accepted[0]
            values[key] = value
            infos[key] = FieldInfo(status=state, raw_value=raw, source=source, reason=reason)
        elif readings:
            raw, source, value, state, reason = readings[-1]
            infos[key] = FieldInfo(status=state, raw_value=raw, source=source, reason=reason)
        else:
            infos[key] = FieldInfo()
    return values, infos

def assemble_description(values, infos):
    """Join explicitly read make/name; never split or infer vehicle properties."""
    if values["description"] is not None or infos["description"].status != FieldState.unknown:
        return
    make = values["make"]
    name_key = "model" if values["model"] is not None else "commercial_name"
    name = values[name_key]
    if make and name:
        description = name if name.casefold().startswith(make.casefold() + " ") else make + " " + name
        values["description"] = description
        infos["description"] = FieldInfo(status=FieldState.extracted, raw_value=description,
            source=" + ".join(dict.fromkeys(filter(None, [infos["make"].source, infos[name_key].source]))),
            reason="assembled_from_explicit_make_and_name")
