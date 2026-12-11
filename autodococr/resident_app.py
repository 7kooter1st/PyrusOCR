"""Entrypoint for either single-model Linux service."""
import os

from .api import create_app
from .config import Settings


def settings_from_environment(environ=None):
    env = os.environ if environ is None else environ
    kind = env.get("PYRUSOCR_MODEL_KIND", "")
    if kind not in {"deepseek", "qwen"}:
        raise ValueError("PYRUSOCR_MODEL_KIND must be deepseek or qwen")
    backend = {"kind": kind, "execution": "resident",
               "model_path": env.get("PYRUSOCR_MODEL_PATH", "/models"),
               "structured_extraction": env.get("PYRUSOCR_STRUCTURED_EXTRACTION", "true")}
    if kind == "qwen":
        backend.update(qwen_8bit=env.get("PYRUSOCR_QWEN_8BIT", "false"),
                       qwen_max_pixels=env.get("PYRUSOCR_QWEN_MAX_PIXELS", "1048576"),
                       num_predict=env.get("PYRUSOCR_MAX_NEW_TOKENS", "4096"))
    return Settings.model_validate({
        "backends": [backend], "max_attempts": 1, "verify_required": False,
        "temp_root": env.get("PYRUSOCR_TEMP_ROOT", "/tmp"),
        "max_file_bytes": env.get("PYRUSOCR_MAX_FILE_BYTES", str(20 * 1024 * 1024)),
        "max_pixels": env.get("PYRUSOCR_MAX_PIXELS", "40000000"),
    }, strict=False)  # Environment variables are strings; keep JSON/API models strict.


def create_resident_app():
    return create_app(settings=settings_from_environment())
