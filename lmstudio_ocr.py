"""Run document OCR through a vision model served by LM Studio."""

from __future__ import annotations

import argparse
import base64
import json
import mimetypes
import sys
import time
import urllib.error
import urllib.request
from pathlib import Path


DEFAULT_PROMPT = (
    "Perform OCR on this document image. Extract all visible text as accurately as "
    "possible. Preserve the original reading order, paragraphs, tables, numbers, "
    "punctuation, and document structure. Do not describe the image and do not add "
    "explanations. Return only the recognized text."
)


def parse_args(model_name: str) -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description=f"OCR an image with {model_name} through LM Studio."
    )
    parser.add_argument("image", nargs="?", help="Path to the image to recognize")
    parser.add_argument("--prompt", default=DEFAULT_PROMPT, help="OCR instruction")
    parser.add_argument("--output", help="Explicit output .txt path")
    parser.add_argument(
        "--max-tokens", type=int, default=4096, help="Maximum response tokens"
    )
    parser.add_argument(
        "--base-url", default="http://127.0.0.1:1234/v1", help="LM Studio API URL"
    )
    return parser.parse_args()


def resolve_image(raw_path: str | None) -> Path:
    if not raw_path:
        raw_path = input("Введите путь к изображению: ").strip().strip('"')
    image_path = Path(raw_path).expanduser().resolve()
    if not image_path.is_file():
        raise FileNotFoundError(f"Изображение не найдено: {image_path}")
    return image_path


def image_data_url(image_path: Path) -> str:
    mime_type = mimetypes.guess_type(image_path.name)[0] or "application/octet-stream"
    encoded = base64.b64encode(image_path.read_bytes()).decode("ascii")
    return f"data:{mime_type};base64,{encoded}"


def recognize(
    image_path: Path,
    model_id: str,
    prompt: str,
    max_tokens: int,
    base_url: str,
) -> tuple[str, float]:
    payload = {
        "model": model_id,
        "messages": [
            {
                "role": "user",
                "content": [
                    {"type": "text", "text": prompt},
                    {
                        "type": "image_url",
                        "image_url": {"url": image_data_url(image_path)},
                    },
                ],
            }
        ],
        "temperature": 0,
        "max_tokens": max_tokens,
        "stream": False,
    }
    request = urllib.request.Request(
        f"{base_url.rstrip('/')}/chat/completions",
        data=json.dumps(payload).encode("utf-8"),
        headers={"Content-Type": "application/json"},
        method="POST",
    )
    started = time.perf_counter()
    try:
        with urllib.request.urlopen(request, timeout=3600) as response:
            body = json.loads(response.read().decode("utf-8"))
    except urllib.error.HTTPError as exc:
        details = exc.read().decode("utf-8", errors="replace")
        raise RuntimeError(f"LM Studio вернул HTTP {exc.code}: {details}") from exc
    except urllib.error.URLError as exc:
        raise RuntimeError(
            "Не удалось подключиться к LM Studio на порту 1234. "
            "Запускайте скрипт через соответствующий run_*.cmd."
        ) from exc

    try:
        result = body["choices"][0]["message"]["content"]
    except (KeyError, IndexError, TypeError) as exc:
        raise RuntimeError(
            "LM Studio вернул неожиданный ответ:\n"
            + json.dumps(body, ensure_ascii=False, indent=2)
        ) from exc
    return result, time.perf_counter() - started


def run(model_id: str, model_name: str, output_dir: Path) -> int:
    args = parse_args(model_name)
    try:
        image_path = resolve_image(args.image)
        output_dir.mkdir(parents=True, exist_ok=True)
        output_path = (
            Path(args.output).expanduser().resolve()
            if args.output
            else output_dir / f"{image_path.stem}_res.txt"
        )

        print("=" * 50)
        print(f"{model_name} OCR via LM Studio")
        print("=" * 50)
        print(f"Изображение: {image_path}")
        print("Распознавание...")
        result, elapsed = recognize(
            image_path, model_id, args.prompt, args.max_tokens, args.base_url
        )
        output_path.parent.mkdir(parents=True, exist_ok=True)
        output_path.write_text(result, encoding="utf-8")

        print("\n" + "=" * 50)
        print("РЕЗУЛЬТАТ")
        print("=" * 50 + "\n")
        print(result)
        print(f"\nВремя: {elapsed:.1f} сек.")
        print(f"Результат сохранён: {output_path}")
        return 0
    except (OSError, RuntimeError, ValueError) as exc:
        print(f"Ошибка: {exc}", file=sys.stderr)
        return 1

