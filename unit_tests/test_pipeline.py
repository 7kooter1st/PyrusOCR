import pytest
from autodococr.adapters import OCRResult
from autodococr.contracts import Options, PipelineError
from autodococr.pipeline import Pipeline
from conftest import FakeBackend

def result(**fields):
    return OCRResult(fields=fields, document_type="sts")

def test_complete_result_no_unneeded_fallback(image_bytes):
    first = FakeBackend(result(vin_pin="ABC1234567890", manufacture_year="2018"))
    second = FakeBackend(result(vin_pin="OTHER1234"), name="second")
    response = Pipeline([first, second]).run(image_bytes, Options(required_fields=["vin_pin"]))
    assert response.requirements_met and response.status == "processed"
    assert response.vehicle.vin_pin == response.document.vin_pin
    assert second.calls == 0
    assert response.vehicle.mileage_km is None
    assert response.field_status["mileage_km"].status.value == "unknown"

def test_missing_required_triggers_fallback(image_bytes):
    first = FakeBackend(result(manufacture_year="2018"))
    second = FakeBackend(result(vin_pin="ABC1234567890"), name="second")
    response = Pipeline([first, second]).run(image_bytes, Options(required_fields=["vin_pin"]))
    assert response.requirements_met and second.calls == 1
    assert response.vehicle.manufacture_year == 2018

def test_backend_failure_triggers_fallback(image_bytes):
    response = Pipeline([FakeBackend(error=True), FakeBackend(result(vin_pin="ABC1234567890"), name="second")]).run(image_bytes)
    assert response.vehicle.vin_pin == "ABC1234567890"
    assert "backend_failed" in [i.code for i in response.issues]

def test_conflict_never_resolved_by_majority(image_bytes):
    backends = [FakeBackend(result(vin_pin="ABC1234567890"), name="a"),
                FakeBackend(result(vin_pin="ABC1234567891"), name="b"),
                FakeBackend(result(vin_pin="ABC1234567890"), name="c")]
    response = Pipeline(backends, max_attempts=3, verify_required=True).run(image_bytes, Options(required_fields=["vin_pin"]))
    assert response.vehicle.vin_pin is None
    assert response.document.vin_pin is None
    assert response.field_status["vin_pin"].status.value == "conflict"
    assert not response.requirements_met

def test_all_failures_are_service_error(image_bytes):
    with pytest.raises(PipelineError) as error:
        Pipeline([FakeBackend(error=True)]).run(image_bytes)
    assert error.value.http_status == 503

def test_mass_inconsistency_nulls_both_masks(image_bytes):
    response = Pipeline([FakeBackend(result(max_permissible_mass_kg="1000", curb_mass_kg="1200"))]).run(image_bytes)
    assert response.vehicle.max_permissible_mass_kg is None
    assert response.document.curb_mass_kg is None
    assert response.field_status["curb_mass_kg"].reason == "mass_inconsistency"

def test_document_type_conflict_rejects(image_bytes):
    first = FakeBackend(result(vin_pin="ABC1234567890"), name="first")
    second = FakeBackend(OCRResult(fields={"vin_pin": "ABC1234567890"}, document_type="epts"), name="second")
    response = Pipeline([first, second], verify_required=True).run(image_bytes, Options(required_fields=["vin_pin"]))
    assert response.status == "rejected" and response.document is None
    assert not response.requirements_met

def test_unknown_document_cannot_meet_empty_requirements(image_bytes):
    response = Pipeline([FakeBackend(OCRResult(text="Случайный текст"))]).run(image_bytes)
    assert response.status == "rejected" and not response.requirements_met

def test_attempt_limit(image_bytes):
    first, second = FakeBackend(error=True), FakeBackend(result(vin_pin="ABC1234567890"), name="second")
    with pytest.raises(PipelineError):
        Pipeline([first, second], max_attempts=1).run(image_bytes)
    assert second.calls == 0

def test_busy_pipeline(image_bytes):
    pipeline = Pipeline([FakeBackend(result(vin_pin="ABC1234567890"))], acquire_timeout=0)
    pipeline._lock.acquire()
    try:
        with pytest.raises(PipelineError) as error:
            pipeline.run(image_bytes)
        assert error.value.code == "busy"
    finally:
        pipeline._lock.release()

def test_description_assembled_only_from_explicit_fields(image_bytes):
    backend = FakeBackend(OCRResult(document_type="epts", fields={"make": "HONDA", "commercial_name": "ACCORD"}))
    response = Pipeline([backend]).run(image_bytes, Options(required_fields=["description"]))
    assert response.vehicle.description == "HONDA ACCORD" and response.requirements_met
    assert response.vehicle.transmission_type is None
    assert response.field_status["description"].reason == "assembled_from_explicit_make_and_name"

def test_empty_model_output_is_partial(image_bytes):
    response = Pipeline([FakeBackend(OCRResult(document_type="sts"))]).run(image_bytes)
    assert response.status == "partial"
    assert all(v is None for v in response.vehicle.model_dump().values())

def test_explicit_absence_conflicts_with_present_value(image_bytes):
    backends = [FakeBackend(result(vin_pin="отсутствует"), name="a"),
                FakeBackend(result(vin_pin="ABC1234567890"), name="b")]
    response = Pipeline(backends).run(image_bytes, Options(required_fields=["vin_pin"]))
    assert response.vehicle.vin_pin is None
    assert response.field_status["vin_pin"].status.value == "conflict"
