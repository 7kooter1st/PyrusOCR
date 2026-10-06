import pytest
from pydantic import ValidationError
from autodococr.contracts import Options
from autodococr.masks import VehicleMask, DOCUMENT_MODELS
from autodococr.normalization import normalize
from autodococr.contracts import FieldState

@pytest.mark.parametrize("field,raw,expected", [
    ("engine_displacement_cm3", "1 998 см³", 1998.0),
    ("engine_power_kw", "108,5 кВт", 108.5),
    ("vehicle_passport_number", "001234", "001234"),
    ("manufacture_year", "2018", 2018),
    ("vin_pin", "abc1234567890", "ABC1234567890"),
    ("electronic_passport_issue_date", "06.10.2020", "2020-10-06"),
])
def test_normalization(field, raw, expected):
    value, state, _ = normalize(field, raw)
    assert value == expected and state == FieldState.extracted

@pytest.mark.parametrize("field,raw", [
    ("vin_pin", "АBC1234567890"),
    ("engine_power_kw", "147 л.с."),
    ("engine_displacement_cm3", "2 л"),
    ("manufacture_year", "20I8"),
    ("electronic_passport_issue_date", "31.02.2020"),
    ("mileage_km", "12 34"),
    ("payload_kg", "1200 / 1400"),
    ("curb_mass_kg", "-10"),
])
def test_ambiguous_or_invalid_values_are_not_repaired(field, raw):
    value, state, _ = normalize(field, raw)
    assert value is None and state == FieldState.invalid

def test_explicit_absence_is_different_from_unknown():
    assert normalize("chassis_number", "отсутствует")[1] == FieldState.not_present
    assert normalize("chassis_number", "неизвестно")[1] == FieldState.unknown

@pytest.mark.parametrize("model", [VehicleMask, *DOCUMENT_MODELS.values()])
def test_masks_include_null_keys_and_forbid_extra(model):
    assert model().model_dump() and all(v is None for v in model().model_dump().values())
    with pytest.raises(ValidationError):
        model(undocumented_field="x")

def test_required_fields_validated_and_deduplicated():
    assert Options(required_fields=["vin_pin", "vin_pin"]).required_fields == ["vin_pin"]
    with pytest.raises(ValidationError):
        Options(required_fields=["vin"])
