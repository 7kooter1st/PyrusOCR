"""Test API: multipart image + required_fields JSON, no retained document data."""
import json
from contextlib import asynccontextmanager
from fastapi import FastAPI, File, Form, Request, UploadFile
from fastapi.exceptions import RequestValidationError
from pydantic import ValidationError
from starlette.concurrency import run_in_threadpool
from starlette.responses import JSONResponse
from .config import Settings
from .contracts import Options, PipelineError, Response
from .masks import FIELDS, VehicleMask, DOCUMENT_MODELS
from .pyrus_api import pyrus_router
from .jobs import JobQueue

class BodyLimitMiddleware:
    """Bound bytes before multipart decoding, including chunked requests."""
    def __init__(self, app, max_bytes):
        self.app, self.max_bytes = app, max_bytes

    async def __call__(self, scope, receive, send):
        if scope["type"] != "http" or scope["method"] not in {"POST", "PUT", "PATCH"}:
            return await self.app(scope, receive, send)
        chunks, total = [], 0
        while True:
            message = await receive()
            if message["type"] == "http.disconnect":
                return
            body = message.get("body", b"")
            total += len(body)
            if total > self.max_bytes:
                response = JSONResponse({"error": {"code": "request_too_large", "message": "Превышен размер запроса"}}, status_code=413)
                return await response(scope, receive, send)
            chunks.append(body)
            if not message.get("more_body", False):
                break
        consumed = False
        async def replay():
            nonlocal consumed
            if not consumed:
                consumed = True
                return {"type": "http.request", "body": b"".join(chunks), "more_body": False}
            return await receive()
        await self.app(scope, replay, send)

def create_app(pipeline=None, settings=None, pyrus_client_factory=None):
    settings = settings or Settings.from_environment()
    pipeline = pipeline or settings.build_pipeline()
    jobs = JobQueue(pipeline, pyrus_client_factory)
    @asynccontextmanager
    async def lifespan(app):
        managed = [b for b in pipeline.backends if callable(getattr(b, "start", None))]
        try:
            for backend in managed:
                await run_in_threadpool(backend.start)
            jobs.start()
            yield
        finally:
            await run_in_threadpool(jobs.close)
            for backend in reversed(managed):
                await run_in_threadpool(backend.close)

    app = FastAPI(title="PyrusOCR", version="0.3.0", lifespan=lifespan,
                  description="API распознавания документов и интеграции с Pyrus")
    app.state.pipeline = pipeline
    app.state.jobs = jobs
    app.include_router(jobs.router)
    app.include_router(pyrus_router(pipeline, pyrus_client_factory))
    app.add_middleware(BodyLimitMiddleware, max_bytes=settings.max_file_bytes + 1024 * 1024)

    @app.exception_handler(PipelineError)
    async def pipeline_error(request, exc):
        return JSONResponse({"error": {"code": exc.code, "message": exc.message}}, status_code=exc.http_status)

    @app.exception_handler(RequestValidationError)
    async def request_error(request, exc):
        # Do not reflect uploaded content or raw recognized values into error logs.
        return JSONResponse({"error": {"code": "invalid_request", "message": "Некорректные параметры запроса"}}, status_code=422)

    @app.get("/health")
    def health():
        return {"status": "ok", "backends": [b.name for b in pipeline.backends]}

    @app.get("/ready")
    def ready():
        # Liveness stays separate; native subprocess models have no warm readiness.
        loaded = all(getattr(b, "ready", False) for b in pipeline.backends)
        return JSONResponse({"status": "ready" if loaded else "not_ready",
                             "backends": [b.name for b in pipeline.backends]},
                            status_code=200 if loaded else 503)

    @app.get("/v1/masks")
    def masks():
        return {"schema_version": "1.0", "vehicle": VehicleMask().model_dump(),
                "documents": {k: model().model_dump() for k, model in DOCUMENT_MODELS.items()},
                "fields": {k: {"type": kind.__name__, "description": description}
                           for k, (kind, description) in FIELDS.items()}}

    @app.post("/v1/recognize", response_model=Response)
    @app.post("/v1/recognize/async", status_code=202, dependencies=[jobs.auth], response_model=jobs.receipt)
    async def recognize(request: Request, file: UploadFile = File(...), required_fields: str = Form("[]"),
                        document_type: str | None = Form(None)):
        try:
            parts = list((await request.form()).multi_items())
            names = [name for name, _ in parts]
            if len(names) != len(set(names)) or set(names) - {"file", "required_fields", "document_type"}:
                raise PipelineError("invalid_request", "Ожидается один файл и однократные известные параметры", 422)
            try:
                options = Options(required_fields=json.loads(required_fields), document_type=document_type)
            except (json.JSONDecodeError, ValidationError, TypeError):
                raise PipelineError("invalid_options", "required_fields должен быть JSON-массивом известных полей; document_type: pts/epts/sts/psm/passport", 422) from None
            data = await file.read(settings.max_file_bytes + 1)
            if len(data) > settings.max_file_bytes:
                raise PipelineError("file_too_large", "Превышен размер файла", 413)
            if request.scope["route"].path.endswith("/async"):
                return await run_in_threadpool(jobs.image, data, options)
            return await run_in_threadpool(pipeline.run, data, options)
        finally:
            await file.close()

    return app

app = create_app()
