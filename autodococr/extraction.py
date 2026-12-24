"""Conservative extraction from text/Markdown/HTML tables and structured outputs."""
import re
from dataclasses import dataclass
from html.parser import HTMLParser
from .adapters import OCRResult
from .masks import FIELDS, DOCUMENT_FIELDS
from .document_extensions import EXTRA_LABELS

ALIASES = {
    "description": ["описание техники"], "vin_pin": ["vin", "pin", "vin/pin", "vin\\pin", "идентификационный номер", "идентификационный номер vin"],
    "manufacture_year": ["год выпуска", "год изготовления"],
    "equipment_type": ["тип техники"], "mileage_km": ["пробег", "пробег км"],
    "operating_hours": ["моточасы", "наработка", "наработка моточасы"],
    "engine_type": ["тип двигателя"], "engine_make": ["марка двигателя", "модель двигателя"],
    "engine_make_type": ["двигатель внутреннего сгорания марка тип", "марка тип двигателя", "модель тип двигателя"],
    "engine_number": ["номер двигателя", "двигатель номер"],
    "engine_power_kw": ["максимальная мощность квт", "мощность квт"],
    "engine_power_hp": ["мощность л с", "мощность двигателя л с"],
    "engine_displacement_cm3": ["рабочий объем цилиндров см3", "рабочий объем цилиндров", "объем двигателя", "объем двигателя см3"],
    "payload_kg": ["грузоподъемность", "грузоподъемность кг"],
    "transmission_type": ["тип кпп", "коробка передач"], "make": ["марка"],
    "model": ["модель"], "make_model": ["марка модель", "марка и модель"],
    "commercial_name": ["коммерческое наименование"],
    "purpose_name": ["наименование определяемое его назначением", "наименование определяемое назначением"],
    "vehicle_type": ["тип тс", "тип транспортного средства"],
    "category": ["категория тс", "категория транспортного средства"],
    "category_convention": ["категория транспортного средства в соответствии с конвенцией о дорожном движении"],
    "category_tr_ts": ["категория в соответствии с тр тс 018/2011", "категория транспортного средства в соответствии с тр тс 018/2011"],
    "chassis_number": ["шасси", "номер шасси рамы", "шасси рама номер", "шасси рама"],
    "body_number": ["кузов", "номер кузова кабины прицепа", "кузов кабина прицеп номер", "кузов кабина прицеп"],
    "body_color": ["цвет", "цвет кузова кабины прицепа", "цвет кузова"],
    "environmental_class": ["экологический класс"],
    "max_permissible_mass_kg": ["технически допустимая максимальная масса транспортного средства кг", "технически допустимая максимальная масса", "технически допустимая масса", "разрешенная максимальная масса кг", "разрешенная максимальная масса"],
    "curb_mass_kg": ["масса в снаряженном состоянии", "масса в снаряженном состоянии кг", "масса без нагрузки кг", "масса без нагрузки"],
    "registration_number": ["государственный регистрационный номер", "регистрационный номер"],
    "type_approval_number": ["одобрение типа тс", "одобрение типа тс номер", "одобрение типа транспортного средства"],
    "passport_number": ["птс", "номер птс", "эптс", "номер эптс", "номер электронного паспорта", "паспорт тс", "паспорт транспортного средства номер"],
    "passport_status": ["статус электронного паспорта"],
    "passport_issue_date": ["дата оформления электронного паспорта"],
}

def label_key(value):
    value = value.casefold().replace("ё", "е").replace("³", "3")
    value = re.sub(r"^\s*\d+[.)]\s*", "", value)
    value = value.replace("№", " ").replace("\\", "/")
    return re.sub(r"\s+", " ", re.sub(r"[^\w/]+", " ", value)).strip()

LOOKUP = {label_key(alias): field for field, aliases in ALIASES.items() for alias in aliases}
LOOKUP.update({
    label_key("идентификационный номер VIN/PIN"): "vin_pin",
    label_key("марка, модель ТС"): "make_model",
    label_key("технически допустимая масса кг"): "max_permissible_mass_kg",
    label_key("мощность двигателя кВт"): "engine_power_kw",
    **{label_key(label): "_power" for label in (
        "мощность", "мощность двигателя", "максимальная мощность", "мощность кВт/л.с.")},
    **{label_key(label): "_usage" for label in ("пробег/моточасы", "пробег моточасы")},
})

class TableText(HTMLParser):
    def __init__(self):
        super().__init__()
        self.parts = []
    def handle_starttag(self, tag, attrs):
        if tag == "tr": self.parts.append("\n|")
        elif tag in {"p", "br", "div"}: self.parts.append("\n")
    def handle_endtag(self, tag):
        if tag in {"td", "th"}: self.parts.append("|")
        elif tag == "tr": self.parts.append("\n")
    def handle_data(self, data):
        self.parts.append(data)

@dataclass
class Extraction:
    vehicle: dict[str, list[str]]
    document: dict[str, list[str]]

def extract(result: OCRResult, doc_type: str) -> Extraction:
    vehicle, document = {}, {}
    if result.pages:
        for page in result.pages:
            reading = extract(page, doc_type)
            for target, source in ((vehicle, reading.vehicle), (document, reading.document)):
                for key, values in source.items():
                    target.setdefault(key, []).extend(values)
        return Extraction(vehicle, document)
    mapping = DOCUMENT_FIELDS.get(doc_type, {})
    lookup = dict(LOOKUP)
    lookup.update({label_key(key): key for key in {*mapping, *FIELDS}})
    lookup.update({label_key(label): key for key, label in EXTRA_LABELS.get(doc_type, {}).items()})
    if doc_type == 'passport':
        lookup[label_key('Паспорт выдан')] = 'issued_by'
    def add(key, raw):
        if key in {"_power", "_usage"}:
            if not raw:
                return
            patterns = {
                "_power": [("engine_power_kw", r"квт|kw"), ("engine_power_hp", r"л\.?\s*с\.?|hp")],
                "_usage": [("mileage_km", r"км|km"), ("operating_hours", r"моточас(?:ы|ов)?|мото[ -]?ч")],
            }[key]
            matches = []
            for target, unit in patterns:
                for match in re.finditer(r"(\d+(?:[.,]\d+)?)\s*(?:" + unit + r")", raw, re.I):
                    matches.append((target, match.group(0), match.span()))
            # Only accept a fully explained expression; do not take the tail of a number.
            remainder = raw
            for _, _, (start, end) in sorted(matches, key=lambda item: item[2][0], reverse=True):
                remainder = remainder[:start] + " " + remainder[end:]
            if matches and not re.sub(r"[\s()/,;]+", "", remainder):
                for target, value, _ in matches:
                    add(target, value)
            return
        if key == "passport_number" and doc_type == "sts":
            key = "vehicle_passport_number"
        if raw is None or not raw.strip():
            return
        raw = raw.strip()
        if key in mapping:
            document.setdefault(key, []).append(raw)
            common = mapping[key]
            if common:
                vehicle.setdefault(common, []).append(raw)
        elif key in FIELDS:
            vehicle.setdefault(key, []).append(raw)
            for document_key, common in mapping.items():
                if common == key:
                    document.setdefault(document_key, []).append(raw)
    for key, raw in result.fields.items():
        add(key, raw)
    text = result.text
    if "<table" in text.casefold():
        parser = TableText()
        parser.feed(text)
        text = "".join(parser.parts)
    pending = None
    for line in text.splitlines():
        line = line.strip().replace("**", "").replace("__", "")
        line = re.sub(r"^\s*#+\s*", "", line)
        if not line or re.fullmatch(r"[|\s:\-]+", line):
            continue
        pair = None
        if "|" in line:
            cells = [v.strip() for v in line.strip("|").split("|")]
            if len(cells) >= 2:
                # Numbered tables may have an initial number column.
                if cells[0].rstrip(".").isdigit() and len(cells) >= 3:
                    cells = cells[1:]
                pair = (cells[0], " ".join(cells[1:]))
        elif ":" in line:
            pair = tuple(line.split(":", 1))
        if pair:
            key = lookup.get(label_key(pair[0]))
            if key:
                if pair[1].strip(): add(key, pair[1])
                else: pending = key
                continue
        key = lookup.get(label_key(line))
        if key:
            pending = key
        elif pending:
            add(pending, line)
            pending = None
    return Extraction(vehicle, document)
