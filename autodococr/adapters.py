"""Backend contract and local model adapters."""
import json
import os
import subprocess
import tempfile
from dataclasses import dataclass, field
from pathlib import Path
from typing import Protocol
from .masks import FIELDS, DOCUMENT_FIELDS

@dataclass
class OCRResult:
    text: str = ""
    fields: dict[str, str | None] = field(default_factory=dict)
    document_type: str | None = None
    structuring_failed: bool = False
    direct: bool = False
    pages: tuple["OCRResult", ...] = ()

class BackendError(Exception):
    pass

class OCRBackend(Protocol):
    name: str
    def recognize(self, image: bytes) -> OCRResult: ...

def decode_output(content: str) -> OCRResult:
    candidate = content.strip()
    if candidate.startswith("```"):
        candidate = "\n".join(candidate.splitlines()[1:-1]).strip()
    if not candidate.startswith("{"):
        return OCRResult(text=content)
    value = json.loads(candidate)
    if not isinstance(value, dict) or not isinstance(value.get("fields"), dict):
        raise ValueError("Expected fields object")
    allowed = set(FIELDS) | {k for m in DOCUMENT_FIELDS.values() for k in m}
    fields = value["fields"]
    if any(k not in allowed for k in fields):
        raise ValueError("Unknown output field")
    if any(v is not None and not isinstance(v, str) for v in fields.values()):
        raise ValueError("Raw field values must be strings or null")
    doc = value.get("document_type", "unknown")
    if doc not in {*DOCUMENT_FIELDS, "unknown"}:
        raise ValueError("Unknown document type")
    return OCRResult(fields=fields, document_type=doc)

class NativeAdapter:
    """Run a model in its existing isolated environment, with disposable files."""
    def __init__(self, kind: str, python: str, model_path: str | None = None,
                 timeout=300, device="cuda", temp_root: str | None = None,
                 structured_extraction=True):
        if kind not in {"qwen", "paddle", "deepseek"}:
            raise ValueError("Unknown native backend")
        self.name, self.kind = kind, kind
        self.python, self.model_path, self.timeout = python, model_path, timeout
        self.device, self.temp_root = device, temp_root
        self.structured_extraction = structured_extraction

    def recognize(self, image):
        worker = Path(__file__).with_name("native_worker.py")
        with tempfile.TemporaryDirectory(prefix="autodococr-", dir=self.temp_root) as tmp:
            image_path = Path(tmp) / "input.png"
            result_path = Path(tmp) / "result.json"
            image_path.write_bytes(image)
            config = {"kind": self.kind, "model_path": self.model_path,
                      "device": self.device, "image": str(image_path),
                      "result": str(result_path), "output": str(Path(tmp) / "output"),
                      "structured_extraction": self.structured_extraction}
            if self.structured_extraction and self.kind != 'paddle':
                from .structuring import build_prompt
                config['structuring_prompt_prefix'] = build_prompt('')[:-2]
            config_path = Path(tmp) / "config.json"
            config_path.write_text(json.dumps(config), encoding="utf-8")
            env = dict(os.environ, PYTHONUTF8="1", TEMP=tmp, TMP=tmp)
            try:
                subprocess.run([self.python, str(worker), str(config_path)],
                    stdout=subprocess.PIPE, stderr=subprocess.PIPE, timeout=self.timeout,
                    env=env, check=True)
                # Never expose subprocess output (it may contain document data).
                result = json.loads(result_path.read_text(encoding="utf-8"))
                if not isinstance(result.get("text"), str) or not result["text"].strip():
                    raise ValueError("Empty recognition")
                recognized = OCRResult(text=result["text"])
                if self.structured_extraction and self.kind != 'paddle':
                    from .structuring import enrich
                    recognized = enrich(recognized, lambda _: result.get('structured_text', ''))
                return recognized
            except (OSError, subprocess.SubprocessError, ValueError, KeyError) as exc:
                raise BackendError("Native backend failed: " + self.kind) from exc
