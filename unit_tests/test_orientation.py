from types import SimpleNamespace
import pytest
from PIL import Image
from autodococr.orientation import correct_orientation

@pytest.mark.parametrize("angle,size", [(0,(600,800)),(90,(800,600)),(180,(600,800)),(270,(800,600))])
def test_osd_rotation(monkeypatch, angle, size):
    monkeypatch.setattr("autodococr.orientation.shutil.which", lambda _: "tesseract")
    monkeypatch.setattr("autodococr.orientation.subprocess.run", lambda *a, **k:
        SimpleNamespace(returncode=0, stdout=f"Rotate: {angle}\nOrientation confidence: 12.5".encode()))
    result, signals = correct_orientation(Image.new("RGB",(600,800)))
    assert result.size == size
    assert bool(signals) == bool(angle)

def test_uncertain_keeps_original(monkeypatch):
    monkeypatch.setattr("autodococr.orientation.shutil.which", lambda _: "tesseract")
    monkeypatch.setattr("autodococr.orientation.subprocess.run", lambda *a, **k:
        SimpleNamespace(returncode=0,stdout=b"Rotate: 90\nOrientation confidence: 1.0"))
    image = Image.new("RGB",(600,800))
    result, signals = correct_orientation(image)
    assert result is image and signals == ["orientation_uncertain"]
