"""Validated settings for the resident Qwen API."""
from typing import Literal
from pydantic import Field
from .resident import ResidentAdapter
from .images import ImagePreprocessor
from .masks import StrictModel
from .pipeline import Pipeline


class BackendConfig(StrictModel):
    kind: Literal["qwen"] = "qwen"
    execution: Literal["resident"] = "resident"
    model_path: str = Field(min_length=1, pattern=r"\S")
    qwen_8bit: bool = True
    structured_extraction: bool = True
    qwen_max_pixels: int = Field(default=1048576, ge=65536)
    num_predict: int = Field(default=4096, ge=1, le=8192)


class Settings(StrictModel):
    backends: list[BackendConfig] = Field(
        default_factory=lambda: [BackendConfig(model_path="/models")], min_length=1, max_length=1)
    max_attempts: Literal[1] = 1
    verify_required: Literal[False] = False
    max_file_bytes: int = Field(default=20 * 1024 * 1024, ge=1024)
    max_pixels: int = Field(default=40_000_000, ge=1000)
    acquire_timeout: float = Field(default=1.0, ge=0, le=60)
    temp_root: str | None = None

    def build_pipeline(self):
        cfg = self.backends[0]
        backend = ResidentAdapter(
            cfg.kind, cfg.model_path, temp_root=self.temp_root,
            qwen_8bit=cfg.qwen_8bit, qwen_max_pixels=cfg.qwen_max_pixels,
            num_predict=cfg.num_predict, structured_extraction=cfg.structured_extraction)
        return Pipeline([backend], max_attempts=1,
                        preprocessor=ImagePreprocessor(self.max_file_bytes, self.max_pixels),
                        acquire_timeout=self.acquire_timeout)
