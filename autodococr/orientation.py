"""Use Tesseract script/orientation detection without retaining input documents."""
from contextvars import ContextVar
import os
import re
import shutil
import subprocess
import tempfile
from pathlib import Path
from PIL import Image, ImageOps


page_trace = ContextVar("page_trace", default=None)


def record_rotation(degrees):
    page = page_trace.get()
    if page is not None:
        page["rotation_clockwise"] = degrees


def deskew(image):
    sample = ImageOps.grayscale(image)
    sample.thumbnail((800, 800))
    mask = sample.point(lambda p: 255 if p < 120 else 0)
    def score(angle):
        rotated = mask.rotate(angle, expand=True, fillcolor=0)
        data = rotated.tobytes()
        width = rotated.width
        rows = [sum(data[i:i+width]) / 255 for i in range(0,len(data),width)]
        return sum((b-a)**2 for a,b in zip(rows,rows[1:]))
    baseline = score(0)
    scores = [(score(a/2),a/2) for a in range(-20,21)]
    best, angle = max(scores)
    if baseline > 0 and best > baseline * 1.5 and .5 <= abs(angle) < 10:
        return image.rotate(angle, resample=Image.Resampling.BICUBIC,
                            expand=True, fillcolor="white"), ["skew_corrected"]
    return image, []


def correct_orientation(image):
    if os.getenv("PYRUSOCR_ORIENTATION") == "paddle":
        from .paddle_orientation import angle
        try:
            rotation = angle(image)
        except Exception:
            corrected, warnings = osd(image)
            return corrected, ["paddle_fallback", *warnings]
        record_rotation((-rotation) % 360)
        if rotation:
            return image.rotate(rotation, expand=True), ["orientation_corrected"]
        return image, []
    return osd(image)


def osd(image):
    executable = shutil.which("tesseract")
    if not executable:
        return image, ["orientation_unavailable"]
    sample = image.copy()
    sample.thumbnail((2400, 2400))
    with tempfile.TemporaryDirectory(prefix="ocr-orientation-") as directory:
        path = Path(directory) / "page.png"
        sample.save(path, dpi=(300, 300))
        try:
            result = subprocess.run(
                [executable, str(path), "stdout", "--psm", "0"],
                capture_output=True, timeout=30, check=False)
        except (OSError, subprocess.TimeoutExpired):
            return image, ["orientation_unavailable"]
    text = result.stdout.decode("utf8", errors="replace")
    angle = re.search(r"Rotate:\s*(0|90|180|270)\b", text)
    confidence = re.search(r"Orientation confidence:\s*([\d.]+)", text)
    if result.returncode or not angle or not confidence or float(confidence[1]) < 5:
        return image, ["orientation_uncertain"]
    rotation = int(angle[1])
    record_rotation(rotation)
    if rotation:
        return image.rotate(-rotation, expand=True), ["orientation_corrected"]
    return image, []
