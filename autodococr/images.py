"""Validate image bytes; no persisted uploads, no destructive enhancement."""
import io
import warnings
from dataclasses import dataclass
from PIL import Image, ImageOps, ImageStat, UnidentifiedImageError
from .contracts import PipelineError
from .orientation import correct_orientation, deskew

@dataclass
class PreparedImage:
    data: bytes
    width: int
    height: int
    warnings: list[str]

class ImagePreprocessor:
    def __init__(self, max_bytes=20 * 1024 * 1024, max_pixels=40_000_000):
        self.max_bytes = max_bytes
        self.max_pixels = max_pixels

    def prepare(self, data: bytes) -> PreparedImage:
        if not data:
            raise PipelineError("empty_file", "Файл пустой", 400)
        if len(data) > self.max_bytes:
            raise PipelineError("file_too_large", "Превышен размер файла", 413)
        if data.startswith(b"%PDF"):
            raise PipelineError("unsupported_format", "PDF пока не поддерживается", 415)
        try:
            with warnings.catch_warnings():
                warnings.simplefilter("error", Image.DecompressionBombWarning)
                with Image.open(io.BytesIO(data)) as original:
                    if original.format not in {"JPEG", "PNG", "WEBP", "TIFF", "BMP"}:
                        raise PipelineError("unsupported_format", "Неподдерживаемый формат", 415)
                    if original.width * original.height > self.max_pixels:
                        raise PipelineError("image_too_large", "Превышено число пикселей", 413)
                    if getattr(original, "n_frames", 1) != 1:
                        raise PipelineError("multiple_frames", "Ожидается один снимок", 415)
                    original.load()
                    image = ImageOps.exif_transpose(original).convert("RGB")
        except (Image.DecompressionBombWarning, Image.DecompressionBombError):
            raise PipelineError("image_too_large", "Превышено число пикселей", 413) from None
        except (UnidentifiedImageError, OSError, ValueError):
            raise PipelineError("invalid_image", "Изображение повреждено или не читается", 415) from None
        image, signals = correct_orientation(image)
        image, skew_signals = deskew(image)
        signals.extend(skew_signals)
        if min(image.size) < 400:
            signals.append("low_resolution")
        gray = ImageOps.grayscale(image)
        # Flat PDF pages can yield a slightly negative variance from rounding.
        if ImageStat.Stat(gray).var[0] < 8 ** 2:
            signals.append("low_contrast")
        out = io.BytesIO()
        image.save(out, format="PNG")
        return PreparedImage(out.getvalue(), image.width, image.height, signals)
