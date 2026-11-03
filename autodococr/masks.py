"""Single source of truth for public masks and field mappings."""
from pydantic import BaseModel, ConfigDict, Field, create_model
from .document_extensions import EXTRA_LABELS

# name: (type, Russian description)
FIELDS = {
    "description": (str, "Описание техники"),
    "vin_pin": (str, "VIN/PIN — идентификационный номер"),
    "manufacture_year": (int, "Год изготовления / выпуска"),
    "equipment_type": (str, "Тип техники, например Б/У до 10 лет"),
    "mileage_km": (float, "Пробег, км"),
    "operating_hours": (float, "Моточасы"),
    "engine_type": (str, "Тип двигателя"),
    "engine_make": (str, "Марка / модель двигателя"),
    "engine_number": (str, "Номер двигателя"),
    "engine_power_kw": (float, "Мощность, кВт"),
    "engine_power_hp": (float, "Мощность, л. с."),
    "engine_displacement_cm3": (float, "Рабочий объём, см³"),
    "payload_kg": (float, "Грузоподъёмность, кг"),
    "transmission_type": (str, "Тип КПП"),
    "make": (str, "Марка"),
    "model": (str, "Модель"),
    "commercial_name": (str, "Коммерческое наименование"),
    "purpose_name": (str, "Наименование, определяемое назначением"),
    "vehicle_type": (str, "Тип ТС"),
    "category": (str, "Категория без уточнения классификации"),
    "category_convention": (str, "Категория по Конвенции"),
    "category_tr_ts": (str, "Категория по ТР ТС 018/2011"),
    "chassis_number": (str, "Шасси / рама"),
    "body_number": (str, "Кузов / кабина / прицеп"),
    "body_color": (str, "Цвет"),
    "environmental_class": (str, "Экологический класс"),
    "max_permissible_mass_kg": (float, "Технически допустимая максимальная масса, кг"),
    "curb_mass_kg": (float, "Масса в снаряжённом состоянии, кг"),
    "registration_number": (str, "Государственный регистрационный номер"),
    "type_approval_number": (str, "Одобрение типа ТС №"),
    "vehicle_passport_number": (str, "Номер паспорта ТС"),
    "electronic_passport_status": (str, "Статус электронного паспорта"),
    "electronic_passport_issue_date": (str, "Дата оформления, YYYY-MM-DD"),
}
EPTS = {
    "passport_number": "vehicle_passport_number",
    "passport_status": "electronic_passport_status",
    "passport_issue_date": "electronic_passport_issue_date",
    **{k: k for k in ("vin_pin", "purpose_name", "make", "commercial_name",
        "category_convention", "category_tr_ts", "engine_number", "chassis_number",
        "body_number", "body_color", "manufacture_year", "engine_displacement_cm3",
        "engine_power_kw", "environmental_class", "max_permissible_mass_kg")},
    "engine_make_type": None,
}
STS = {k: k for k in ("registration_number", "vin_pin", "vehicle_type", "category",
    "manufacture_year", "chassis_number", "body_number", "body_color",
    "type_approval_number", "environmental_class", "vehicle_passport_number",
    "max_permissible_mass_kg", "curb_mass_kg")}
STS["make_model"] = "description"
PTS = {k: k for k in ("vin_pin", "vehicle_type", "category", "manufacture_year",
    "engine_number", "chassis_number", "body_number", "body_color", "engine_power_kw",
    "engine_power_hp", "engine_displacement_cm3", "environmental_class",
    "max_permissible_mass_kg", "curb_mass_kg")}
PTS.update(passport_number="vehicle_passport_number", make_model="description", engine_make_type=None)
PTS.update(make='make', model='model', engine_type='engine_type', type_approval_number='type_approval_number', registration_number='registration_number')
EPTS.update(model='model', engine_type='engine_type', transmission_type='transmission_type', curb_mass_kg='curb_mass_kg')
DOCUMENT_FIELDS = {"epts": EPTS, "pts": PTS, "sts": STS}
DOCUMENT_FIELDS['psm'] = {k: k for k in ('manufacture_year', 'engine_number', 'body_color', 'curb_mass_kg', 'registration_number')}
DOCUMENT_FIELDS['passport'] = {}
for doc_type, labels in EXTRA_LABELS.items():
    for key in labels:
        DOCUMENT_FIELDS[doc_type].setdefault(key, None)

class StrictModel(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True, allow_inf_nan=False)

def make_mask(name, definitions):
    return create_model(name, __base__=StrictModel, **{
        key: (kind | None, Field(default=None, description=label))
        for key, (kind, label) in definitions.items()
    })

VehicleMask = make_mask("VehicleMask", FIELDS)
DOCUMENT_MODELS = {}
for doc_type, mapping in DOCUMENT_FIELDS.items():
    definitions = {k: FIELDS[v] if v else (str, EXTRA_LABELS.get(doc_type, {}).get(k, "Исходный реквизит документа"))
                   for k, v in mapping.items()}
    DOCUMENT_MODELS[doc_type] = make_mask(doc_type.upper() + "Mask", definitions)
EPTSMask = DOCUMENT_MODELS["epts"]
PTSMask = DOCUMENT_MODELS["pts"]
STSMask = DOCUMENT_MODELS["sts"]
PSMMask = DOCUMENT_MODELS['psm']
PassportMask = DOCUMENT_MODELS['passport']
