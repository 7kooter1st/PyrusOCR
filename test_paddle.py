from paddleocr import PaddleOCRVL
import os
import sys

OUTPUT_PATH = r"D:\AI\paddle_output"


def get_image_path():
    image_path = sys.argv[1] if len(sys.argv) > 1 else input(
        "Введите путь к изображению: "
    )
    image_path = os.path.abspath(os.path.expanduser(image_path.strip().strip('"')))
    if not os.path.isfile(image_path):
        raise FileNotFoundError(f"Изображение не найдено:\n{image_path}")
    return image_path


IMAGE_PATH = get_image_path()

os.makedirs(OUTPUT_PATH, exist_ok=True)

print("Загрузка PaddleOCR-VL...")

pipeline = PaddleOCRVL(
    pipeline_version="v1.6",
    device="gpu:0"
)

print("Модель загружена.")
print("Распознавание:", IMAGE_PATH)

output = pipeline.predict(IMAGE_PATH)

for res in output:
    print("\n========== РЕЗУЛЬТАТ ==========")
    res.print()

    res.save_to_json(
        save_path=OUTPUT_PATH
    )

    res.save_to_markdown(
        save_path=OUTPUT_PATH
    )

print("\nГотово.")
print("Результаты сохранены в:", OUTPUT_PATH)
