import json
from fastapi.testclient import TestClient
from autodococr.adapters import OCRResult
from autodococr.api import create_app
from autodococr.config import Settings
from autodococr.pipeline import Pipeline
from conftest import FakeBackend

def client(result=None, **kwargs):
    backend = FakeBackend(result or OCRResult(document_type="sts", fields={"vin_pin": "ABC1234567890"}))
    return TestClient(create_app(Pipeline([backend]), **kwargs)), backend

def test_recognize_contract(image_bytes):
    api, backend = client()
    response = api.post("/v1/recognize", files={"file": ("input.png", image_bytes, "image/png")},
                        data={"required_fields": '["vin_pin"]'})
    assert response.status_code == 200
    body = response.json()
    assert body["requirements_met"] and body["vehicle"]["vin_pin"] == "ABC1234567890"
    assert body["vehicle"]["mileage_km"] is None
    assert body["document"]["vin_pin"] == body["vehicle"]["vin_pin"]


def test_partial_response(image_bytes):
    api, backend = client()
    response = api.post("/v1/recognize", files={"file": ("input.png", image_bytes)},
                        data={"required_fields": '["manufacture_year"]'})
    assert response.status_code == 200
    assert response.json()["status"] == "partial"
    assert response.json()["missing_required_fields"] == ["manufacture_year"]


def test_unknown_required_field_does_not_run_model(image_bytes):
    api, backend = client()
    response = api.post("/v1/recognize", files={"file": ("input.png", image_bytes)},
                        data={"required_fields": '["made_up"]'})
    assert response.status_code == 422 and backend.calls == 0
    assert response.json()["error"]["code"] == "invalid_options"


def test_file_size_limit_before_recognition(image_bytes):
    api, backend = client(settings=Settings(max_file_bytes=1024))
    response = api.post("/v1/recognize", files={"file": ("input.png", image_bytes)})
    assert response.status_code == 413 and backend.calls == 0


def test_body_limit_chunked_request():
    api, backend = client(settings=Settings(max_file_bytes=1024))
    response = api.post("/v1/recognize", content=iter([b"a" * 600000, b"b" * 600000]),
                        headers={"Content-Type": "application/octet-stream"})
    assert response.status_code == 413 and backend.calls == 0


def test_corrupt_image_does_not_run_model():
    api, backend = client()
    response = api.post("/v1/recognize", files={"file": ("input.jpg", b"broken")})
    assert response.status_code == 415 and backend.calls == 0


def test_masks_and_openapi():
    api, _ = client()
    response = api.get("/v1/masks")
    assert set(response.json()["documents"]) == {"pts", "epts", "sts", "psm", "passport"}
    assert "vin_pin" in response.json()["vehicle"]
    assert "/v1/recognize" in api.get("/openapi.json").json()["paths"]


def test_health_does_not_claim_model_readiness():
    api, backend = client()
    assert api.get("/health").json() == {"status": "ok", "backends": ["fake"]}
    assert backend.calls == 0

def test_multiple_files_are_rejected_instead_of_selecting_last(image_bytes):
    api, backend = client()
    response = api.post("/v1/recognize", files=[("file", ("first.png", image_bytes)), ("file", ("second.png", image_bytes))])
    assert response.status_code == 422 and backend.calls == 0

def test_unknown_form_parameter_is_rejected(image_bytes):
    api, backend = client()
    response = api.post("/v1/recognize", files={"file": ("input.png", image_bytes)}, data={"unexpected": "value"})
    assert response.status_code == 422 and backend.calls == 0
