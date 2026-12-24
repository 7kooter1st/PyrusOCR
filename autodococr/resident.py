"""A model loaded once per API process, with disposable request artifacts."""
import gc
import os
import logging
import sys
import tempfile
import threading
from pathlib import Path

from .adapters import BackendError, OCRResult

# Use the server's configured handler so startup readiness is visible in Docker logs.
logger = logging.getLogger("uvicorn.error")


class ResidentAdapter:
    def __init__(self, kind, model_path, *, temp_root=None, qwen_8bit=False,
                 qwen_max_pixels=None, num_predict=4096, loader=None,
                 structured_extraction=True):
        if kind not in {"deepseek", "qwen"}:
            raise ValueError("Resident backend must be deepseek or qwen")
        self.name = self.kind = kind
        self.model_path = model_path
        self.temp_root = temp_root
        self.qwen_8bit = qwen_8bit
        self.qwen_max_pixels = qwen_max_pixels
        self.num_predict = num_predict
        self.structured_extraction = structured_extraction
        self.direct = (kind == "qwen" and structured_extraction
                       and os.getenv("PYRUSOCR_DIRECT_JSON", "false").lower() == "true")
        self._loader = loader
        self._recognize = None
        self._lock = threading.Lock()

    @property
    def ready(self):
        return self._recognize is not None

    def start(self):
        with self._lock:
            if self.ready:
                return
            if not Path(self.model_path).is_dir():
                raise RuntimeError("Local model directory is missing: " + self.kind)
            from .model_runtime import load_runtime
            loader = self._loader or load_runtime
            try:
                self._recognize = loader(
                    self.kind, self.model_path, qwen_8bit=self.qwen_8bit,
                    qwen_max_pixels=self.qwen_max_pixels, num_predict=self.num_predict)
                if not callable(self._recognize):
                    self._recognize = None
                    raise ValueError("Invalid runtime")
            except Exception:
                raise RuntimeError("Model initialization failed: " + self.kind) from None
            logger.info("Direct JSON: %s, orientation: %s", self.direct,
                        os.getenv("PYRUSOCR_ORIENTATION", "osd"))
            logger.info("Model loaded and ready: %s", self.kind)

    def recognize(self, image, *, hint=None):
        with self._lock:
            if not self.ready:
                raise BackendError("Model is not ready: " + self.kind)
            try:
                with tempfile.TemporaryDirectory(prefix="pyrusocr-", dir=self.temp_root) as tmp:
                    image_path = Path(tmp) / "input.png"
                    image_path.write_bytes(image)
                    output = Path(tmp) / "output"
                    output.mkdir()
                    if self.direct:
                        from .direct import read_page
                        return read_page(lambda prompt, limit: self._recognize.query(
                            image_path, prompt, limit), hint)
                    text = self._recognize(image_path, output)
                    if not isinstance(text, str) or not text.strip():
                        raise ValueError("Empty recognition")
                    result = OCRResult(text=text)
                    if self.structured_extraction and hasattr(self._recognize, 'structure'):
                        from .structuring import enrich
                        result = enrich(result, lambda prompt: self._recognize.structure(
                            prompt, image_path, output))
                    return result
            except Exception:
                # Model exceptions can include recognized text; expose no raw details.
                raise BackendError("Resident backend failed: " + self.kind) from None

    def close(self):
        with self._lock:
            self._recognize = None
            gc.collect()
            torch = sys.modules.get("torch")
            if torch is not None and torch.cuda.is_available():
                torch.cuda.empty_cache()
