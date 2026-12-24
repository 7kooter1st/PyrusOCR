import os
from contextlib import nullcontext
from threading import Event
from unittest.mock import MagicMock

import fakeredis
import httpx
import pytest
import redis
from fastapi.testclient import TestClient

from autodococr.adapters import OCRResult
from autodococr.api import create_app
from autodococr.pipeline import Pipeline
from conftest import FakeBackend

AUTH = {"Authorization": "Bearer test"}
PATH = "/v1/pyrus/process/async"
BODY = dict(task_id=101, form_id=20, attachment_id=77, mode="apply")


@pytest.fixture
def setup(monkeypatch, image_bytes):
    url = os.getenv("TEST_REDIS_URL")
    db = redis.Redis.from_url(url) if url else fakeredis.FakeRedis()
    monkeypatch.setenv("PYRUSOCR_QUEUE_KEY", "ocr:fake")
    monkeypatch.setattr(redis.Redis, "from_url", lambda *a, **k: db)
    monkeypatch.setenv("PYRUSOCR_QUEUE_TOKEN", "test")
    monkeypatch.setenv("PYRUSOCR_REDIS_URL", "redis://queue")
    monkeypatch.setenv("PYRUS_ACCESS_TOKEN", "test")
    monkeypatch.setenv("PYRUSOCR_QUEUE_LIMIT", "1")
    monkeypatch.delenv("PYRUSOCR_CALLBACK_URL", raising=False)
    monkeypatch.delenv("PYRUS_TASK_ID", raising=False)
    backend = FakeBackend(OCRResult(document_type="pts", fields={"vin_pin":"XTA210990Y1234567"}))
    remote = MagicMock()
    remote.get_task.return_value = dict(id=101, form_id=20, fields=[
        dict(id=314, value=None), dict(id=8, type="file", code="FilesForRecognition",
                                        value=[dict(id=78), dict(id=77)])])
    remote.get_form.return_value = dict(id=20, fields=[
        dict(id=314, type="text", code="VehiclePassportVIN")])
    remote.download.return_value = image_bytes

    def factory(cfg):
        assert cfg.task_id == 101
        remote.config = cfg
        return nullcontext(remote)

    def app():
        return create_app(Pipeline([backend]), pyrus_client_factory=factory)
    return app, remote, db


def test_accept_during_inference_and_bound_queue(setup):
    app, remote, db = setup
    entered, release, done = Event(), Event(), Event()
    data = remote.download.return_value

    def download(fid):
        assert fid == 77
        entered.set()
        release.wait(5)
        return data

    remote.download.side_effect = download
    def updated(body):
        if remote.update_fields.call_count == 2:
            done.set()
    remote.update_fields.side_effect = updated
    with TestClient(app(), headers=AUTH) as c:
        assert c.post(PATH, json=BODY).status_code == 202
        assert entered.wait(3)
        assert c.post(PATH, json=BODY).status_code == 202
        assert c.get("/v1/queue/status").json()["waiting"] == 1
        assert c.post(PATH, json=BODY).status_code == 429
        release.set()
        assert done.wait(3)
    assert remote.update_fields.call_args.args[0]["field_updates"] == [
        {"id":314,"value":"XTA210990Y1234567"}]
    assert db.xlen("ocr:fake") == 0


def test_auth_and_no_result_sink(setup, image_bytes):
    app, remote, db = setup
    c = TestClient(app())
    assert c.post(PATH, json=BODY).status_code == 401
    assert c.post(PATH, json={**BODY,"task_id":0}, headers=AUTH).status_code == 422
    assert c.post(PATH, json={**BODY,"mode":"preview"}, headers=AUTH).status_code == 503
    assert c.post("/v1/recognize/async",files={"file":image_bytes},headers=AUTH).status_code == 503
    assert db.xlen("ocr:fake") == 0


@pytest.mark.parametrize("change", ["wrong_task_file","removed","wrong_form","preview","image","task_only"])
def test_delivery(setup, monkeypatch, change, image_bytes):
    app, remote, db = setup
    monkeypatch.setenv("PYRUSOCR_CALLBACK_URL", "https://receiver.example/result")
    delivered = Event()
    events = []

    def post(self, url, *, json, headers):
        assert headers["Idempotency-Key"] == json["job_id"]
        events.append(json)
        delivered.set()
        return httpx.Response(204)

    monkeypatch.setattr(httpx.Client, "post", post)
    body = BODY.copy()
    if change == "task_only":
        body = {"task_id": 101}
    if change == "wrong_task_file":
        body["attachment_id"] = 91
    if change == "removed":
        task = remote.get_task.return_value
        remote.get_task.side_effect = [task, {**task,"fields":task["fields"][:1]}]
    if change == "wrong_form":
        body["form_id"] = 21
    if change == "preview":
        body["mode"] = "preview"
    with TestClient(app(), headers=AUTH) as c:
        if change == "image":
            r = c.request("POST","/v1/recognize/async",files={"file":image_bytes})
        else:
            r = c.request("POST",PATH,json=body)
        assert r.status_code == 202 and delivered.wait(3)
        assert events[0]["job_id"] == r.json()["job_id"]
        assert events[0]["status"] == ("completed" if change in {"image","preview","task_only"} else "failed")
        assert db.xlen("ocr:fake") == 0
    if change == "task_only":
        assert [c.args[0] for c in remote.download.call_args_list] == [78, 77]
        remote.update_fields.assert_called_once()
    else:
        remote.update_fields.assert_not_called()
    if change in {"wrong_task_file","wrong_form","image"}:
        remote.download.assert_not_called()


@pytest.mark.parametrize("mode,current,write", [
    ("fill_empty", "ЗАМЕНИТЕ: VIN", False),
    ("replace_placeholders", " Замените: VIN ", True),
    ("replace_placeholders", "заменить", True),
    ("replace_placeholders", "TEST", False),
    ("replace_placeholders", "заменить после проверки", False),
    ("overwrite", "old", True),
    ("overwrite", "XTA210990Y1234567", False),
])
def test_saved_report(setup, mode, current, write):
    app, remote, db = setup
    remote.get_task.return_value["fields"][0]["value"] = current
    service = app()
    with TestClient(service, headers=AUTH) as c:
        receipt = c.post(PATH, json={**BODY, "save_result": True, "fill_mode": mode}).json()
    path = "/v1/jobs/" + receipt["job_id"]
    client = TestClient(service)
    assert client.get(path).status_code == 401
    response = client.get(path, headers=AUTH)
    assert response.headers["cache-control"] == "no-store"
    result = response.json()["result"]
    assert result["write_performed"] == write == remote.update_fields.called
    assert result["files"][0]["result"]["document"]
    key = service.state.jobs.report_key(receipt["job_id"])
    assert 0 < db.ttl(key) <= 3600
    db.delete(key)
    assert client.get(path, headers=AUTH).status_code == 404


def test_preview_report_and_opt_out(setup):
    app, remote, db = setup
    service = app()
    c = TestClient(service, headers=AUTH)
    for extra in ({"fill_mode": "bad"}, {"save_result": "true"}):
        assert c.post(PATH, json={**BODY, **extra}).status_code == 422
    for save, status, fid in [(True, "completed", 77), (True, "failed", 999), (False, None, 77)]:
        body = {**BODY, "save_result": save, "mode": "preview" if save else "apply", "attachment_id": fid}
        job = c.post(PATH, json=body).json()["job_id"]
        url = "/v1/jobs/" + job
        if save:
            assert c.get(url).json()["status"] == "queued"
        _, fields = db.xrange("ocr:fake")[0]
        db.delete("ocr:fake")
        service.state.jobs.execute(fields)
        if save:
            assert c.get(url).json()["status"] == status
            remote.update_fields.assert_not_called()
        else:
            assert c.get(url).status_code == 404


def test_saved_pages_on_write_error(setup):
    from autodococr.contracts import PipelineError
    app, remote, db = setup
    remote.update_fields.side_effect = PipelineError("pyrus_request_failed", "private", 502)
    with TestClient(app(), headers=AUTH) as c:
        receipt = c.post(PATH, json={**BODY, "save_result": True}).json()
    report = TestClient(c.app, headers=AUTH).get("/v1/jobs/" + receipt["job_id"]).json()
    assert report["status"] == "failed"
    assert report["result"]["files"][0]["pages"][0]["extracted_count"] == 1
    assert report["result"]["write_performed"] is None
