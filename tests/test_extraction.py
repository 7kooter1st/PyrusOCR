from autodococr.adapters import OCRResult
from autodococr.classifier import classify
from autodococr.extraction import extract

def test_sts_reference_to_passport_does_not_classify_as_pts():
    text = "Свидетельство о регистрации транспортного средства\nПаспорт транспортного средства №: 00123"
    assert classify(OCRResult(text=text)) == "sts"

def test_sts_reference_to_electronic_passport_does_not_classify_as_epts():
    text = "Свидетельство о регистрации транспортного средства\nНомер электронного паспорта: 00123"
    assert classify(OCRResult(text=text)) == "sts"

def test_markdown_numbered_labels_and_units():
    text = "| № | Поле | Значение |\n|---|---|---|\n| 1 | Идентификационный номер | ABC1234567890 |\n| 2 | Год изготовления | 2018 |"
    result = extract(OCRResult(text=text), "epts")
    assert result.vehicle["vin_pin"] == ["ABC1234567890"]
    assert result.vehicle["manufacture_year"] == ["2018"]

def test_html_table():
    result = extract(OCRResult(text="<table><tr><td>Цвет</td><td>Синий</td></tr></table>"), "sts")
    assert result.vehicle["body_color"] == ["Синий"]

def test_multiline_label():
    result = extract(OCRResult(text="Год выпуска\n2019\nVIN/PIN: ABC1234567890"), "sts")
    assert result.vehicle["manufacture_year"] == ["2019"]
    assert result.vehicle["vin_pin"] == ["ABC1234567890"]

def test_combined_fields_preserved_without_guessing():
    result = extract(OCRResult(fields={"make_model": "HONDA ACCORD"}), "sts")
    assert result.vehicle["description"] == ["HONDA ACCORD"]
    assert "make" not in result.vehicle and "model" not in result.vehicle

def test_sts_passport_number_alias():
    result = extract(OCRResult(text="Паспорт ТС: 001234"), "sts")
    assert result.vehicle["vehicle_passport_number"] == ["001234"]

def test_unknown_document():
    assert classify(OCRResult(text="Чек магазина")) == "unknown"

def test_power_units_inside_combined_label():
    result = extract(OCRResult(text="Мощность двигателя: 110 кВт (150 л.с.)"), "pts")
    assert result.vehicle["engine_power_kw"] == ["110 кВт"]
    assert result.vehicle["engine_power_hp"] == ["150 л.с."]

def test_combined_usage_label_with_explicit_unit():
    result = extract(OCRResult(text="Пробег/моточасы: 120000 км"), "sts")
    assert result.vehicle["mileage_km"] == ["120000 км"]
    assert "operating_hours" not in result.vehicle

def test_unlabelled_power_unit_is_not_guessed():
    result = extract(OCRResult(text="Мощность двигателя: 150"), "pts")
    assert "engine_power_kw" not in result.vehicle and "engine_power_hp" not in result.vehicle
