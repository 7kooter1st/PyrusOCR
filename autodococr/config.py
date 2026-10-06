"""Strict local backend configuration; no model weights or documents in config."""
import os
from pathlib import Path
from typing import Literal
from pydantic import Field, model_validator
from .adapters import LMStudioAdapter, NativeAdapter
from .images import ImagePreprocessor
from .masks import StrictModel
from .pipeline import Pipeline

class BackendConfig(StrictModel):
    kind: Literal["lmstudio", "qwen", "paddle", "deepseek"]
    model: str | None = None
    base_url: str = "http://127.0.0.1:1234/v1"
    python: str | None = None
    model_path: str | None = None
    device: str = "cuda"
    timeout: int = Field(default=180, ge=1, le=3600)
    switch_model: str | None = None
    lms_executable: str | None = None

    @model_validator(mode="after")
    def check_backend(self):
        if self.kind == "lmstudio" and not self.model:
            raise ValueError("LM Studio model identifier required")
        if self.switch_model and (self.kind != "lmstudio" or not self.lms_executable):
            raise ValueError("Switching needs LM Studio executable")
        if self.kind != "lmstudio" and not self.python:
            raise ValueError("Native backend python executable required")
        if self.kind in {"qwen", "deepseek"} and not self.model_path:
            raise ValueError("Local model_path required")
        return self

class Settings(StrictModel):
    backends: list[BackendConfig] = Field(default_factory=lambda: [BackendConfig(kind="lmstudio", model="gemma4-ocr")], min_length=1)
    max_attempts: int = Field(default=2, ge=1, le=4)
    verify_required: bool = False
    max_file_bytes: int = Field(default=20 * 1024 * 1024, ge=1024)
    max_pixels: int = Field(default=40_000_000, ge=1000)
    acquire_timeout: float = Field(default=1.0, ge=0, le=60)
    temp_root: str | None = None

    @model_validator(mode="after")
    def verification_possible(self):
        identifiers = [(b.kind, b.model if b.kind == "lmstudio" else b.model_path) for b in self.backends]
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
            if cfg.kind == "lmstudio":
                backends.append(LMStudioAdapter(cfg.model, cfg.base_url, cfg.timeout,
                    cfg.switch_model, cfg.lms_executable))
            else:
                backends.append(NativeAdapter(cfg.kind, cfg.python, cfg.model_path,
                    cfg.timeout, cfg.device, self.temp_root))
        return Pipeline(backends, max_attempts=self.max_attempts, verify_required=self.verify_required,
            preprocessor=ImagePreprocessor(self.max_file_bytes, self.max_pixels),
            acquire_timeout=self.acquire_timeout)
