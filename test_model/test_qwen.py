from transformers import Qwen3VLForConditionalGeneration, AutoProcessor
import torch
import os
import sys
import time

MODEL_PATH = r"D:\AI\models\Qwen3-VL-8B-Instruct"
OUTPUT_PATH = r"D:\AI\qwen_output"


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

print("==========================================")
print("        Qwen3-VL-8B OCR TEST")
print("==========================================")

print("Torch:", torch.__version__)
print("CUDA:", torch.cuda.is_available())

if torch.cuda.is_available():
    print("GPU:", torch.cuda.get_device_name(0))
    print(
        "VRAM:",
        round(torch.cuda.get_device_properties(0).total_memory / 1024**3, 2),
        "GB"
    )
else:
    raise RuntimeError("CUDA недоступна. Qwen будет слишком медленным на CPU.")

if not os.path.exists(MODEL_PATH):
    raise FileNotFoundError(
        f"Модель не найдена:\n{MODEL_PATH}"
    )

if not os.path.exists(IMAGE_PATH):
    raise FileNotFoundError(
        f"Изображение не найдено:\n{IMAGE_PATH}"
    )

print("\nЗагрузка процессора...")

processor = AutoProcessor.from_pretrained(
    MODEL_PATH,
    local_files_only=True
)

print("Загрузка Qwen3-VL...")

start_load = time.time()

model = Qwen3VLForConditionalGeneration.from_pretrained(
    MODEL_PATH,
    dtype="auto",
    device_map="auto",
    local_files_only=True
)

model.eval()

print(
    f"Модель загружена за {time.time() - start_load:.1f} сек."
)

print("Устройство модели:", model.device)

# -------------------------------------------------
# Запрос к модели
# -------------------------------------------------

image_uri = IMAGE_PATH

messages = [
    {
        "role": "user",
        "content": [
            {
                "type": "image",
                "image": image_uri,
            },
            {
                "type": "text",
                "text": (
                    "Perform OCR on this document image. "
                    "Extract all visible text as accurately as possible. "
                    "Preserve the original reading order, paragraphs, "
                    "numbers, punctuation, and document structure. "
                    "Do not describe the image and do not add explanations. "
                    "Return only the recognized text."
                ),
            },
        ],
    }
]

print("\nПодготовка изображения...")

inputs = processor.apply_chat_template(
    messages,
    tokenize=True,
    add_generation_prompt=True,
    return_dict=True,
    return_tensors="pt"
)

inputs = inputs.to(model.device)

print("Распознавание текста...")

start_inference = time.time()

with torch.inference_mode():
    generated_ids = model.generate(
        **inputs,
        max_new_tokens=2048,
        do_sample=False
    )

elapsed = time.time() - start_inference

# Убираем входные токены, оставляем только ответ Qwen
generated_ids_trimmed = [
    output_ids[len(input_ids):]
    for input_ids, output_ids
    in zip(inputs.input_ids, generated_ids)
]

result = processor.batch_decode(
    generated_ids_trimmed,
    skip_special_tokens=True,
    clean_up_tokenization_spaces=False
)[0]

print("\n==========================================")
print("               РЕЗУЛЬТАТ")
print("==========================================\n")

print(result)

print("\n==========================================")
print(f"Время распознавания: {elapsed:.1f} сек.")
print("==========================================")

# -------------------------------------------------
# Сохраняем результат
# -------------------------------------------------

result_file = os.path.join(
    OUTPUT_PATH,
    "qwen_result.txt"
)

with open(
    result_file,
    "w",
    encoding="utf-8"
) as f:
    f.write(result)

print("\nРезультат сохранён:")
print(result_file)

if torch.cuda.is_available():
    print(
        "Максимально использовано VRAM:",
        round(torch.cuda.max_memory_allocated() / 1024**3, 2),
        "GB"
    )
