# Запуск PyrusOCR на Ubuntu 24.04 без Docker

Резидентный API загружает модель при старте и не перезагружает между запросами. На T4 16 ГБ запускайте только одну модель в каждый момент. FP16 DeepSeek и INT8 Qwen на T4 пока не проверены реальным GPU-прогоном; потребуется проверить качество и память. Перезапуск процесса заново загружает веса. Используйте один Uvicorn worker.

## Установка

Установите `python3-venv`, `python3-pip`, `git`, `libgl1`, `libglib2.0-0`, `libgomp1`. Склонируйте репозиторий и из его корня создайте окружения:

```bash
python3 -m venv deepseek_env
python3 -m venv qwen_env
./deepseek_env/bin/python -m pip install --upgrade pip
./qwen_env/bin/python -m pip install --upgrade pip
./deepseek_env/bin/python -m pip install torch==2.6.0 torchvision==0.21.0 --index-url https://download.pytorch.org/whl/cu118
./deepseek_env/bin/python -m pip install -r requirements/container-deepseek.txt
./qwen_env/bin/python -m pip install torch==2.11.0 torchvision==0.26.0 --index-url https://download.pytorch.org/whl/cu128
./qwen_env/bin/python -m pip install -r requirements/container-qwen.txt
./deepseek_env/bin/python -m pip install -r requirements/download.txt
./deepseek_env/bin/python -m pip check
./qwen_env/bin/python -m pip check
```

Понадобится доступ к PyPI, PyTorch, GitHub и Hugging Face и доверие к корпоративному CA. Обновление системного хранилища сертификатов не всегда автоматически применяется ко всем Python-клиентам; при ошибках TLS обратитесь к администратору. Не отключайте проверку TLS. В `nvidia-smi` драйвер должен поддерживать CUDA 12.8 для Qwen. Веса скачиваются отдельно:

```bash
./deepseek_env/bin/python download_models.py deepseek
./deepseek_env/bin/python download_models.py qwen
./deepseek_env/bin/python run/prepare_deepseek_t4.py
```

Скрипт проверяет контрольную сумму Python-кода закреплённой версии и создаёт `models/DeepSeek-OCR-2-T4`, заменяя жёсткий BF16 на FP16. Исходная папка не изменяется. Веса в двух папках связаны hard links; они должны быть на одной файловой системе, не изменяйте веса на месте. При сбое скрипта проверьте неполную целевую папку перед повтором.

## Запуск

```bash
bash run/start_native_linux.sh deepseek
# либо, остановив первый процесс Ctrl+C:
bash run/start_native_linux.sh qwen
```

Qwen по умолчанию использует INT8. API доступен только на сервере: DeepSeek порт 8001, Qwen 8002. В другом терминале:

```bash
curl --fail http://127.0.0.1:8001/ready
curl --fail -F 'file=@test.png' -F 'document_type=sts' http://127.0.0.1:8001/v1/recognize
```

`/ready` показывает готовность; лог Model loaded and ready появляется один раз на процесс. Для Qwen замените порт на 8002. API не защищён авторизацией. Для удалённого доступа используйте согласованный SSH-туннель или защищённый прокси. Процесс останавливается при завершении SSH-сессии; для постоянной службы настройте systemd согласно политике сервера. Выход за VRAM возможен даже при INT8, особенно на больших изображениях. Параметр `PYRUSOCR_QWEN_MAX_PIXELS` ограничивает размер визуального входа и влияет на качество.
