import io
import pytest
from PIL import Image
from autodococr.contracts import PipelineError
from autodococr.images import ImagePreprocessor

def test_corrupt_image():
    with pytest.raises(PipelineError) as error:
        ImagePreprocessor().prepare(b"not an image")
    assert error.value.code == "invalid_image"

def test_pdf_explicitly_rejected():
    with pytest.raises(PipelineError) as error:
        ImagePreprocessor().prepare(b"%PDF-1.7")
    assert error.value.code == "unsupported_format"

def test_size_limit(image_bytes):
    with pytest.raises(PipelineError) as error:
        ImagePreprocessor(max_bytes=10).prepare(image_bytes)
    assert error.value.http_status == 413

def test_exif_orientation():
    image = Image.new("RGB", (600, 800), "white")
    exif = image.getexif()
    exif[274] = 6
    out = io.BytesIO()
    image.save(out, "JPEG", exif=exif)
    result = ImagePreprocessor().prepare(out.getvalue())
    assert (result.width, result.height) == (800, 600)

def test_pixel_limit(image_bytes):
    with pytest.raises(PipelineError):
        ImagePreprocessor(max_pixels=100).prepare(image_bytes)
