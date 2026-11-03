"""Heading classifier; references to PTS inside STS do not change its type."""
import re
from .adapters import OCRResult

def classify(result: OCRResult, hint: str | None = None) -> str:
    if hint:
        return hint
    if result.document_type in {"pts", "epts", "sts", "psm", "passport"}:
        return result.document_type
    text = re.sub(r"\s+", " ", result.text).casefold()
    if "паспорт самоходной машины" in text or "паспорт самоходной машины и других видов техники" in text:
        return "psm"
    if "паспорт гражданина российской федерации" in text:
        return "passport"
    if all(label in text for label in ('российская федерация', 'паспорт выдан', 'код подразделения')):
        return "passport"
    if "свидетельство о регистрации" in text or "свидетельство регистрации" in text:
        return "sts"
    if "электронного паспорта" in text or "электронный паспорт" in text or "эптс" in text:
        return "epts"
    if "паспорт транспортного средства" in text:
        return "pts"
    return "unknown"
