"""PP-LCNet_x1_0_doc_ori, CPU only. The class is the current clockwise angle."""
from functools import lru_cache
import os
from PIL import Image


@lru_cache(maxsize=1)
def session():
    import onnxruntime as ort
    options = ort.SessionOptions()
    options.intra_op_num_threads = 2
    options.log_severity_level = 3
    return ort.InferenceSession(os.getenv("PYRUSOCR_ORIENTATION_MODEL", "/opt/ocr/ori.onnx"),
                                options, providers=["CPUExecutionProvider"])


def angle(image):
    import numpy as np
    scale = 256 / min(image.size)
    size = tuple(round(d * scale) for d in image.size)
    # Bound intermediate allocation for extremely long strips.
    if max(size) > 16384:
        raise ValueError("Unsupported aspect ratio")
    sample = image.convert("RGB").resize(size, Image.Resampling.BILINEAR)
    x, y = ((d - 224) // 2 for d in size)
    data = np.array(sample.crop((x, y, x + 224, y + 224)), np.float32) / 255
    data = (data - [.485, .456, .406]) / [.229, .224, .225]
    tensor = data.transpose(2, 0, 1)[None].astype("float32")
    model = session()
    scores = model.run(None, {model.get_inputs()[0].name: tensor})[0].flatten()
    if scores.size != 4 or not np.isfinite(scores).all():
        raise ValueError("Invalid orientation output")
    return int(scores.argmax()) * 90
