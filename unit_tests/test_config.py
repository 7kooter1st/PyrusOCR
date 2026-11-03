import pytest
from pydantic import ValidationError
from autodococr.config import Settings

def test_verification_needs_two_backends():
    with pytest.raises(ValidationError):
        Settings(verify_required=True)

def test_duplicate_models_not_valid_configuration():
    with pytest.raises(ValidationError):
        Settings.model_validate({"backends": [{"kind": "qwen", "python": "python", "model_path": "a"}, {"kind": "qwen", "python": "python", "model_path": "a"}]})

def test_native_requires_explicit_runtime_and_weights():
    with pytest.raises(ValidationError):
        Settings.model_validate({"backends": [{"kind": "qwen"}]})
