"""Heading classifier; references to PTS inside STS do not change its type."""
import re
from .adapters import OCRResult

def classify(result: OCRResult, hint: str | None = None) -> str:
    if hint:
        return hint
    if result.document_type in {"pts", "epts", "sts"}:
        return result.document_type
    text = re.sub(r"\s+", " ", result.text).casefold()
    if "свидетельство о регистрации" in text or "свидетельство регистрации" in text:
        return "sts"
    if "электронного паспорта" in text or "электронный паспорт" in text or "эптс" in text:
        return "epts"
    if "паспорт транспортного средства" in text:
        return "pts"
    return "unknown"
