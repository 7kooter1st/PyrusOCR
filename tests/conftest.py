import io
import pytest
from PIL import Image
from autodococr.adapters import OCRResult, BackendError

@pytest.fixture
def image_bytes():
    output = io.BytesIO()
    Image.new("RGB", (800, 600), "white").save(output, "PNG")
    return output.getvalue()

class FakeBackend:
    def __init__(self, result=None, *, name="fake", error=False):
        self.name, self.result, self.error, self.calls = name, result, error, 0
    def recognize(self, image):
        self.calls += 1
        if self.error:
            raise BackendError("backend unavailable")
        return self.result
