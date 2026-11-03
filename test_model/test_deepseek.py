from transformers import AutoModel, AutoTokenizer
import torch
import os
import sys

MODEL_PATH = r"D:\AI\models\DeepSeek-OCR-2"
OUTPUT_PATH = r"D:\AI\deepseek_output"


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

print("Загрузка DeepSeek-OCR-2...")

tokenizer = AutoTokenizer.from_pretrained(
    MODEL_PATH,
    trust_remote_code=True
)

model = AutoModel.from_pretrained(
    MODEL_PATH,
    trust_remote_code=True,
    use_safetensors=True
)

model = model.eval().cuda().to(torch.bfloat16)

print("Модель загружена на GPU.")

prompt = "<image>\nFree OCR."

result = model.infer(
    tokenizer,
    prompt=prompt,
    image_file=IMAGE_PATH,
    output_path=OUTPUT_PATH,
    base_size=1024,
    image_size=768,
    crop_mode=True,
    save_results=True
)

print("\nРезультат:")
print(result)
