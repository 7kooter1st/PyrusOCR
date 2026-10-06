from pathlib import Path

from lmstudio_ocr import run


if __name__ == "__main__":
    raise SystemExit(
        run(
            model_id="gemma4-ocr",
            model_name="Gemma 4 26B A4B Q8_0",
            output_dir=Path(__file__).resolve().parent / "gemma4_output",
        )
    )

