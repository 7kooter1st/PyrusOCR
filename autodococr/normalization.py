"""Safe normalization; ambiguous values remain null."""
import math
import re
from datetime import date, datetime
from .masks import FIELDS
from .contracts import FieldState

ABSENT = {"отсутствует", "не предусмотрено", "нет", "не установлен", "не установлено", "не указано", "-", "—"}
UNREADABLE = {"не читается", "нечитаемо", "unreadable"}
UNITS = {
    "mileage_km": r"(?:км|km)", "operating_hours": r"(?:моточас(?:ы|ов)?|мото[ -]?ч|ч|h)",
    "engine_power_kw": r"(?:квт|kw)", "engine_power_hp": r"(?:л\.?\s*с\.?|hp)",
    "engine_displacement_cm3": r"(?:см[³3]|cm[³3])",
    "payload_kg": r"(?:кг|kg)", "max_permissible_mass_kg": r"(?:кг|kg)",
    "curb_mass_kg": r"(?:кг|kg)",
}

def normalize(field, raw):
    raw = raw.strip()
    lowered = raw.casefold().replace("ё", "е")
    if lowered in ABSENT:
        return None, FieldState.not_present, "explicit_absence"
    if lowered in UNREADABLE:
        return None, FieldState.unreadable, "explicit_unreadable"
    if lowered in {"null", "unknown", "неизвестно", "n/a"} or not raw:
        return None, FieldState.unknown, "unknown_value"
    if field == "electronic_passport_issue_date" or field.endswith('_date'):
        for fmt in ("%Y-%m-%d", "%d.%m.%Y"):
            try:
                return datetime.strptime(raw, fmt).date().isoformat(), FieldState.extracted, None
            except ValueError:
                pass
        return None, FieldState.invalid, "invalid_date"
    kind = FIELDS[field][0] if field in FIELDS else str
    if field == 'series' and not re.fullmatch(r'\d{2}\s?\d{2}', raw):
        return None, FieldState.invalid, 'invalid_passport_series'
    if field == 'number' and not re.fullmatch(r'\d{6}', raw):
        return None, FieldState.invalid, 'invalid_passport_number'
    if field == 'subdivision_code' and not re.fullmatch(r'\d{3}-\d{3}', raw):
        return None, FieldState.invalid, 'invalid_subdivision_code'
    if kind in {float, int}:
        clean = raw.replace("\u00a0", " ").strip()
        if field in UNITS:
            clean = re.sub(r"\s*" + UNITS[field] + r"\s*$", "", clean, flags=re.I)
        # Spaces are accepted only as thousands groups, not as multiple unrelated numbers.
        if not re.fullmatch(r"(?:\d+|\d{1,3}(?: \d{3})+)(?:[.,]\d+)?", clean):
            return None, FieldState.invalid, "ambiguous_number_or_unit"
        value = float(clean.replace(" ", "").replace(",", "."))
        if not math.isfinite(value):
            return None, FieldState.invalid, "non_finite_number"
        if kind is int:
            if not value.is_integer() or not 1800 <= value <= date.today().year:
                return None, FieldState.invalid, "invalid_year"
            value = int(value)
        return value, FieldState.extracted, None
    if field == "vin_pin":
        value = raw.upper()
        # PIN is not necessarily a 17-character VIN. Do not repair O/0 or Cyrillic.
        if not re.fullmatch(r"[A-Z0-9]{4,30}", value):
            return None, FieldState.invalid, "invalid_identifier_characters_or_length"
        return value, FieldState.extracted, None
    return re.sub(r"\s+", " ", raw), FieldState.extracted, None
