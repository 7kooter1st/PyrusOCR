"""Backend contract and local model adapters."""
import json
from dataclasses import dataclass, field
from typing import Protocol
from .masks import FIELDS, DOCUMENT_FIELDS

@dataclass
class OCRResult:
    text: str = ""
    fields: dict[str, str | None] = field(default_factory=dict)
    document_type: str | None = None
    structuring_failed: bool = False
    direct: bool = False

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
