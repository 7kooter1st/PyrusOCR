from autodococr.evaluation import compare

def test_evaluation_distinguishes_false_values_missing_and_false_fill():
    expected = {"vin_pin": "ABC1234", "manufacture_year": 2018, "payload_kg": None}
    actual = {"vin_pin": "ABC1235", "manufacture_year": None, "payload_kg": 1000.0}
    metrics = compare(expected, actual)
    assert metrics["vin_pin"]["wrong_accepted"] == 1
    assert metrics["manufacture_year"]["missed_present"] == 1
    assert metrics["payload_kg"]["filled_absent"] == 1
