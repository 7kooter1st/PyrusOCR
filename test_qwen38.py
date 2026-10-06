from pathlib import Path

from lmstudio_ocr import run


if __name__ == "__main__":
    raise SystemExit(
        run(
            model_id="qwen38-ocr",
            model_name="Qwen3.8 27B Q8_0",
            output_dir=Path(__file__).resolve().parent / "qwen38_output",
        )
    )

