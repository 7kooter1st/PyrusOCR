"""Bounded RAM-only streams. One consumer per model, optional expiring job reports."""
import json
import logging
import os
import secrets
import threading
import time
import uuid
from typing import Literal
from urllib.parse import urlsplit

import httpx
import redis
from fastapi import APIRouter, Depends, Header, Response
from pydantic import PositiveInt, StrictBool

from .contracts import Options, PipelineError
from .masks import StrictModel
from .pyrus_client import PyrusClient, PyrusConfig
from .pyrus_mapping import FillMode, load_mapping
from .pyrus_service import PyrusService

log = logging.getLogger("uvicorn.error")


class JobRequest(StrictModel):
    save_result: StrictBool = False
    fill_mode: FillMode = "fill_empty"
    task_id: PositiveInt
    attachment_id: PositiveInt | None = None
    form_id: PositiveInt | None = None
    mode: Literal["apply", "preview"] = "apply"


class Receipt(StrictModel):
    job_id: str
    status: Literal["queued"] = "queued"


class WaitingPipeline:
    """Only queue consumers wait when a synchronous call owns the GPU."""
    def __init__(self, pipeline):
        self.pipeline = pipeline

    def _wait(self, method, data, *args):
        while True:
            try:
                return method(data, *args)
            except PipelineError as exc:
                if exc.code != "busy":
                    raise
                time.sleep(0.25)

    def run(self, data, options=None):
        return self._wait(self.pipeline.run, data, options)

    def run_pages(self, pages):
        return self._wait(self.pipeline.run_pages, list(pages))


class JobQueue:
    receipt = Receipt

    def __init__(self, pipeline, factory=None):
        self.pipeline = WaitingPipeline(pipeline)
        self.factory = factory or PyrusClient
        self.key = os.getenv("PYRUSOCR_QUEUE_KEY", "ocr:" + pipeline.backends[0].name)
        self.ttl = int(os.getenv("PYRUSOCR_RESULT_TTL_SECONDS", "3600"))
        if not 1 <= self.ttl <= 86400:
            raise ValueError("PYRUSOCR_RESULT_TTL_SECONDS must be 1..86400")
        self.limit = int(os.getenv("PYRUSOCR_QUEUE_LIMIT", "100"))
        self.token = os.getenv("PYRUSOCR_QUEUE_TOKEN")
        self.callback = os.getenv("PYRUSOCR_CALLBACK_URL")
        self.secret = os.getenv("PYRUSOCR_CALLBACK_TOKEN")
        if self.callback:
            url = urlsplit(self.callback)
            if url.scheme != "https" or not url.hostname or url.username or url.password:
                raise ValueError("PYRUSOCR_CALLBACK_URL must be an HTTPS URL without userinfo")
        url = os.getenv("PYRUSOCR_REDIS_URL")
        self.db = redis.Redis.from_url(url, socket_timeout=5, socket_connect_timeout=2,
                                      retry_on_timeout=False) if url and self.token else None
        self.stop = threading.Event()
        self.thread = None
        self.auth = Depends(self.authorize)
        self.router = APIRouter(dependencies=[self.auth], tags=["Queue"])
        self.router.post("/v1/pyrus/process/async", status_code=202,
                         response_model=Receipt)(self.pyrus)
        self.router.get("/v1/queue/status")(self.status)
        self.router.get("/v1/jobs/{job_id}")(self.report)

    def report_key(self, job):
        return f"{self.key}:result:{job}"

    def report(self, job_id: uuid.UUID, response: Response):
        try:
            data = self.db.get(self.report_key(job_id))
        except redis.RedisError:
            raise PipelineError("queue_unavailable", "Redis недоступен", 503) from None
        if data is None:
            raise PipelineError("result_not_found", "Результат отсутствует или истёк", 404)
        response.headers["Cache-Control"] = "no-store"
        return json.loads(data)

    def save(self, event):
        try:
            self.db.set(self.report_key(event["job_id"]), json.dumps(event, ensure_ascii=False), ex=self.ttl)
        except (redis.RedisError, TypeError, ValueError):
            log.error("Result storage failed for job %s", event["job_id"])

    def authorize(self, authorization: str = Header("")):
        if self.db is None:
            raise PipelineError("queue_disabled", "Очередь не настроена", 503)
        if not secrets.compare_digest(authorization.encode(), ("Bearer " + self.token).encode()):
            raise PipelineError("unauthorized", "Требуется токен очереди", 401)

    def status(self):
        try:
            return {"waiting": self.db.xlen(self.key), "limit": self.limit,
                    "worker_alive": bool(self.thread and self.thread.is_alive())}
        except redis.RedisError:
            raise PipelineError("queue_unavailable", "Redis недоступен", 503) from None

    def pyrus(self, body: JobRequest):
        if body.mode == "preview" and not self.callback and not body.save_result:
            raise PipelineError("callback_required", "Для preview задайте save_result=true или получателя", 503)
        cfg = PyrusConfig.from_environment(body.task_id)
        if not (cfg.access_token or (cfg.login and cfg.security_key)):
            raise PipelineError("pyrus_not_configured", "Требуется авторизация Pyrus", 503)
        return self.enqueue({"pyrus": body.model_dump_json()}, save=body.save_result)

    def image(self, data, options):
        if not self.callback:
            raise PipelineError("callback_required", "Не задан получатель результата", 503)
        if not data:
            raise PipelineError("empty_file", "Файл пустой", 400)
        return self.enqueue({"image": data, "options": options.model_dump_json()})

    def enqueue(self, fields, save=False):
        job = str(uuid.uuid4())
        try:
            for _ in range(10):
                try:
                    with self.db.pipeline() as tx:
                        tx.watch(self.key)
                        if tx.xlen(self.key) >= self.limit:
                            raise PipelineError("queue_full", "Очередь заполнена", 429)
                        tx.multi()
                        tx.xadd(self.key, {**fields, "job": job})
                        if save:
                            tx.set(self.report_key(job), Receipt(job_id=job).model_dump_json(), ex=self.ttl)
                        tx.execute()
                        return Receipt(job_id=job)
                except redis.WatchError:
                    continue
        except redis.RedisError:
            pass
        raise PipelineError("queue_unavailable", "Очередь недоступна", 503)

    def start(self):
        if self.db is not None:
            self.stop.clear()
            self.thread = threading.Thread(target=self.consume, daemon=True)
            self.thread.start()

    def close(self):
        self.stop.set()
        if self.thread:
            self.thread.join()
        if self.db is not None:
            self.db.close()

    def consume(self):
        while not self.stop.is_set():
            try:
                batch = self.db.xread({self.key: "0-0"}, count=1, block=1000)
                if batch and not self.stop.is_set():
                    entry, fields = batch[0][1][0]
                    # Claim before external effects. Never replay an ambiguous Pyrus POST.
                    if self.db.xdel(self.key, entry):
                        self.execute(fields)
                    del fields
                del batch
            except Exception:
                log.error("Queue read or dispatch failed")
                self.stop.wait(2)

    def execute(self, fields):
        save = False
        event = {"job_id": fields[b"job"].decode(), "status": "completed"}
        try:
            if b"pyrus" in fields:
                req = JobRequest.model_validate_json(fields[b"pyrus"])
                save = req.save_result
                if save:
                    self.save({"job_id": event["job_id"], "status": "processing"})
                event.update(task_id=req.task_id, attachment_id=req.attachment_id)
                with self.factory(PyrusConfig.from_environment(req.task_id)) as client:
                    service = PyrusService(client, self.pipeline, load_mapping(os.getenv("PYRUS_MAPPING_PATH")))
                    result = service.process(req.mode, attachment_id=req.attachment_id, form_id=req.form_id, fill_mode=req.fill_mode)
                if result.get("apply_blocked") or (result["errors"] and not any(
                        p["extracted_count"] for f in result["files"] for p in f["pages"])):
                    event["status"] = "blocked"
            else:
                options = Options.model_validate_json(fields[b"options"])
                result = self.pipeline.run(fields[b"image"], options).model_dump(mode="json")
            event["result"] = result
        except PipelineError as exc:
            event.update(status="failed", error={"code": exc.code})
            if hasattr(exc, "report"):
                event["result"] = exc.report
        except Exception:
            event.update(status="failed", error={"code": "processing_failed"})
        if save:
            self.save(event)
        log.info("Job %s %s", event["job_id"], event["status"])
        if self.callback:
            headers = {"Idempotency-Key": event["job_id"]}
            if self.secret:
                headers["Authorization"] = "Bearer " + self.secret
            for delay in (0, 1, 3):
                time.sleep(delay)
                try:
                    with httpx.Client(timeout=10, trust_env=False, follow_redirects=False) as client:
                        response = client.post(self.callback, headers=headers, json=event)
                    if response.is_success:
                        return
                    if response.status_code < 500 and response.status_code != 429:
                        break
                except httpx.HTTPError:
                    continue
            log.error("Callback delivery failed for job %s", event["job_id"])
