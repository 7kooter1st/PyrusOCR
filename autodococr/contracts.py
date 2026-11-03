from enum import Enum
from typing import Literal
from pydantic import Field, field_validator
from .masks import StrictModel, VehicleMask, EPTSMask, PTSMask, STSMask, PSMMask, PassportMask, FIELDS

class DocumentType(str, Enum):
    pts = "pts"
    epts = "epts"
    sts = "sts"
    psm = "psm"
    passport = "passport"
    unknown = "unknown"

class FieldState(str, Enum):
    extracted = "extracted"
    unknown = "unknown"
    not_present = "not_present"
    unreadable = "unreadable"
    invalid = "invalid"
    conflict = "conflict"

class Options(StrictModel):
    required_fields: list[str] = Field(default_factory=list)
    document_type: Literal["pts", "epts", "sts", "psm", "passport"] | None = None

    @field_validator("required_fields")
    @classmethod
    def validate_fields(cls, values):
        if any(v not in FIELDS for v in values):
            raise ValueError("Unknown required field")
        return list(dict.fromkeys(values))

class FieldInfo(StrictModel):
    status: FieldState = FieldState.unknown
    raw_value: str | None = None
    source: str | None = None
    reason: str | None = None

class Issue(StrictModel):
    code: str
    field: str | None = None
    message: str

class Response(StrictModel):
    schema_version: str = "1.0"
    request_id: str
    status: Literal["processed", "partial", "rejected"]
    document_type: DocumentType
    requirements_met: bool
    missing_required_fields: list[str]
    vehicle: VehicleMask
    document: EPTSMask | PTSMask | STSMask | PSMMask | PassportMask | None
    field_status: dict[str, FieldInfo]
    document_field_status: dict[str, FieldInfo]
    issues: list[Issue]
    attempts: list[str]
    duration_ms: float

class PipelineError(Exception):
    def __init__(self, code: str, message: str, http_status: int = 422):
        self.code, self.message, self.http_status = code, message, http_status
        super().__init__(message)
