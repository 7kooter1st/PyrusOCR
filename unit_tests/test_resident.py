from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from pydantic import ValidationError

from autodococr.adapters import BackendError
from autodococr.api import create_app
from autodococr.config import Settings
from autodococr.pipeline import Pipeline
from autodococr.resident import ResidentAdapter
from autodococr.resident_app import settings_from_environment


def test_api_loads_once_for_multiple_requests_and_unloads_on_shutdown(tmp_path, image_bytes):
    loads, jobs = [], []
    model = tmp_path / "weights"
    model.mkdir()

    def load(*args, **kwargs):
        loads.append(args)
        def recognize(image, output):
            assert image.read_bytes() == image_bytes
            jobs.append(image.parent)
            (output / "artifact.txt").write_text("private document")
            return "Свидетельство о регистрации транспортного средства"
        return recognize

    backend = ResidentAdapter("qwen", str(model), temp_root=str(tmp_path), loader=load)
    app = create_app(Pipeline([backend]))
    assert not backend.ready and not loads
    with TestClient(app) as client:
        assert client.get("/ready").status_code == 200
        for _ in range(2):
            response = client.post("/v1/recognize", files={"file": ("input.png", image_bytes)},
                                   data={"document_type": "sts"})
            assert response.status_code == 200
        assert len(loads) == 1 and len(jobs) == 2
        assert backend.ready
        assert all(not path.exists() for path in jobs)
    assert not backend.ready


def test_start_is_idempotent_and_restart_reloads(tmp_path):
    loads = []
    def load(*args, **kwargs):
        loads.append(1)
        return lambda image, output: "text"
    backend = ResidentAdapter("deepseek", str(tmp_path), loader=load)
    backend.start()
    backend.start()
    assert len(loads) == 1
    backend.close()
    backend.start()
    assert len(loads) == 2
    backend.close()


@pytest.mark.parametrize("result", [None, "", "   ", RuntimeError("PRIVATE_DOCUMENT")])
def test_bad_inference_cleans_files_and_keeps_model_loaded(tmp_path, image_bytes, result):
    jobs = []
    def recognize(image, output):
        jobs.append(image.parent)
        (output / "artifact.txt").write_text("private")
        if isinstance(result, Exception):
            raise result
        return result
    backend = ResidentAdapter("qwen", str(tmp_path), temp_root=str(tmp_path),
                              loader=lambda *args, **kwargs: recognize)
    backend.start()
    with pytest.raises(BackendError) as exc:
        backend.recognize(image_bytes)
    assert "PRIVATE_DOCUMENT" not in str(exc.value)
    assert backend.ready and all(not path.exists() for path in jobs)
    backend.close()


def test_not_ready_is_not_successful_health(tmp_path, image_bytes):
    backend = ResidentAdapter("qwen", str(tmp_path))
    with pytest.raises(BackendError):
        backend.recognize(image_bytes)
    # No lifespan entered: readiness must not claim that a model has been loaded.
    client = TestClient(create_app(Pipeline([backend])))
    assert client.get("/ready").status_code == 503
    assert client.get("/health").status_code == 200


def test_startup_failure_closes_already_loaded_models(tmp_path):
    first = ResidentAdapter("deepseek", str(tmp_path), loader=lambda *a, **k: lambda *a: "text")
    def fail(*args, **kwargs):
        raise RuntimeError("PRIVATE_STARTUP_DETAILS")
    second = ResidentAdapter("qwen", str(tmp_path), loader=fail)
    with pytest.raises(RuntimeError, match="Model initialization failed: qwen") as exc:
        with TestClient(create_app(Pipeline([first, second]))):
            pytest.fail("Failed startup must not serve requests")
    assert "PRIVATE_STARTUP_DETAILS" not in str(exc.value)
    assert not first.ready and not second.ready


def test_missing_model_directory_fails_before_loader(tmp_path):
    backend = ResidentAdapter("qwen", str(tmp_path / "missing"))
    with pytest.raises(RuntimeError, match="directory is missing"):
        backend.start()
    assert not backend.ready


def test_resident_configuration_requires_no_subprocess_python(tmp_path):
    settings = Settings.model_validate({"backends": [
        {"kind": "qwen", "execution": "resident", "model_path": str(tmp_path),
         "qwen_8bit": True, "qwen_max_pixels": 1048576}]})
    backend = settings.build_pipeline().backends[0]
    assert isinstance(backend, ResidentAdapter) and not backend.ready
    assert backend.qwen_8bit and backend.qwen_max_pixels == 1048576


@pytest.mark.parametrize("backend", [
    {"kind": "paddle", "execution": "resident", "python": "python"},
    {"kind": "ollama", "execution": "resident", "model": "anything"},
    {"kind": "deepseek", "execution": "resident", "model_path": "weights", "qwen_8bit": True},
    {"kind": "qwen", "execution": "resident", "model_path": "weights", "device": "cpu"},
    {"kind": "qwen", "python": "python", "model_path": "weights", "qwen_8bit": True},
])
def test_unsupported_resident_options_fail_explicitly(backend):
    with pytest.raises(ValidationError):
        Settings.model_validate({"backends": [backend]})


def test_service_environment_is_validated_without_loading_models():
    settings = settings_from_environment({"PYRUSOCR_MODEL_KIND": "qwen", "PYRUSOCR_QWEN_8BIT": "true"})
    assert settings.backends[0].qwen_8bit
    assert settings.backends[0].model_path == "/models"
    assert settings.max_attempts == 1 and not settings.verify_required
    with pytest.raises(ValueError):
        settings_from_environment({"PYRUSOCR_MODEL_KIND": "paddle"})
    with pytest.raises(ValidationError):
        settings_from_environment({"PYRUSOCR_MODEL_KIND": "qwen", "PYRUSOCR_QWEN_8BIT": "maybe"})
