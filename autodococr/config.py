"""Strict local backend configuration; no model weights or documents in config."""
import os
from pathlib import Path
from typing import Literal
from pydantic import Field, model_validator
from .adapters import NativeAdapter
from .ollama_adapter import OllamaAdapter, validate_local_url
from .images import ImagePreprocessor
from .masks import StrictModel
from .pipeline import Pipeline

class BackendConfig(StrictModel):
    kind: Literal["qwen", "paddle", "deepseek", "ollama"]
    model: str | None = None
    base_url: str = "http://127.0.0.1:11434"
    num_ctx: int = Field(default=8192, ge=1024, le=32768)
    num_predict: int = Field(default=4096, ge=1, le=8192)
    python: str | None = None
    model_path: str | None = None
    device: str = "cuda"
    timeout: int = Field(default=180, ge=1, le=3600)

    @model_validator(mode="after")
    def check_backend(self):
        if self.kind == "ollama":
            if not self.model or not self.model.strip():
                raise ValueError("Ollama model tag required")
            validate_local_url(self.base_url)
            return self
        if not self.python:
            raise ValueError("Native backend python executable required")
        if self.kind in {"qwen", "deepseek"} and not self.model_path:
            raise ValueError("Local model_path required")
        return self

class Settings(StrictModel):
    backends: list[BackendConfig] = Field(default_factory=lambda: [BackendConfig(kind="deepseek", python=str(Path(__file__).resolve().parents[1] / "deepseek_env/Scripts/python.exe"), model_path=str(Path(__file__).resolve().parents[1] / "models/DeepSeek-OCR-2"), timeout=600)], min_length=1)
    max_attempts: int = Field(default=2, ge=1, le=4)
    verify_required: bool = False
    max_file_bytes: int = Field(default=20 * 1024 * 1024, ge=1024)
    max_pixels: int = Field(default=40_000_000, ge=1000)
    acquire_timeout: float = Field(default=1.0, ge=0, le=60)
    temp_root: str | None = None

    @model_validator(mode="after")
    def verification_possible(self):
        identifiers = [(b.kind, b.model if b.kind == "ollama" else b.model_path) for b in self.backends]
        if len(identifiers) != len(set(identifiers)):
            raise ValueError("Duplicate backend configuration")
        if self.verify_required and (len(self.backends) < 2 or self.max_attempts < 2):
            raise ValueError("Verification requires at least two backends and attempts")
        return self

    @classmethod
    def from_environment(cls):
        path = os.environ.get("AUTODOCOCR_CONFIG")
        return cls.model_validate_json(Path(path).read_text(encoding="utf-8-sig")) if path else cls()

    def build_pipeline(self):
        backends = []
        for cfg in self.backends:
            if cfg.kind == "ollama":
                backends.append(OllamaAdapter(cfg.model, cfg.base_url, cfg.timeout, cfg.num_ctx, cfg.num_predict))
            else:
                backends.append(NativeAdapter(cfg.kind, cfg.python, cfg.model_path,
                    cfg.timeout, cfg.device, self.temp_root))
        return Pipeline(backends, max_attempts=self.max_attempts, verify_required=self.verify_required,
            preprocessor=ImagePreprocessor(self.max_file_bytes, self.max_pixels),
            acquire_timeout=self.acquire_timeout)
