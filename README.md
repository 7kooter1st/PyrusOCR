# PyrusOCR

[Асинхронный API и Redis Streams](docs/queue.md) · [Техническая документация](docs/PyrusOCR-Technical.docx)

## Ubuntu и Docker

Два независимых GPU-сервиса с загрузкой модели один раз при старте: **DeepSeek-OCR-2** и **Qwen3-VL-8B-Instruct**. Каждый предоставляет API распознавания и Pyrus-маршруты. Веса подключаются отдельно, вне образов.

[Развёртывание, сборка образов и обновления](docs/deployment.md).

## Клонирование репозитория

```powershell
git clone https://github.com/7kooter1st/PyrusOCR.git
cd PyrusOCR
```

Для SSH-доступа добавьте публичный ключ в настройки GitHub. Затем выполните
инструкции запуска ниже. Веса моделей, виртуальные окружения, документы,
результаты OCR и локальные конфиги не входят в репозиторий.
При использовании `config.native.example.json` замените пути `D:/AI/`
на путь к вашей копии проекта и подготовьте нужные модельные окружения.

Модуль распознавания ПТС, ЭПТС и СТС автомобилей и спецтехники.
Один запрос содержит один снимок. Данные извлекаются только из документа.

## Запуск

Python 3.12+. Из корня проекта:

```powershell
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements-dev.txt
Copy-Item config.example.json config.local.json
.\run\run_api.cmd
```

API: http://127.0.0.1:8000, Swagger: http://127.0.0.1:8000/docs.
API тестовый, без авторизации, запускается только на loopback.
Один процесс / один worker: блокировка защищает переключение GPU-моделей.
При занятости синхронный метод возвращает 503 busy. Для постановки в очередь используйте методы /async.

Если venv создался без pip:
`python -m pip --python .venv/Scripts/python.exe install -r requirements-dev.txt`.
В ограниченном окружении задайте TEMP и TMP в доступный локальный каталог `.tmp`.

## Модели

Поддерживаются локальные DeepSeek OCR, Qwen3-VL-8B и PaddleOCR.
Без локального конфига API использует DeepSeek OCR из deepseek_env.
`config.example.json` содержит пример Qwen и Paddle; настройте пути под свой ПК.
`run/run_api.cmd` использует config.local.json, если файл существует.

`config.native.example.json` подключает существующие окружения Qwen и Paddle.
Для DeepSeek: kind=deepseek, python=путь к deepseek_env/Scripts/python.exe,
model_path=путь к models/DeepSeek-OCR-2, device=cuda.
Тяжёлые зависимости изолированы; API-окружению не нужны torch/transformers/paddle.
Нативный worker загружает модель на каждый проход: это стартовая интеграция,
для скорости следующая оптимизация — отдельный долгоживущий worker.
Paddle может скачивать свой кэш моделей при первом запуске.

## API

Описание запросов и ответов: [api/README.md](api/README.md).
Получение документов из Pyrus и заполнение пустых полей: [api/pyrus/README.md](api/pyrus/README.md).
Схемы OpenAPI и данных: [api/schemas/](api/schemas/).

## Пайплайн

ImagePreprocessor → classifier → adapter → extractor → normalizer → validator → response.
Классификация выполняется по OCR-тексту/ответу vision-модели: отдельный предварительный
классификатор изображений пока не обучен. Изображение обрабатывается целиком.
Подготовка учитывает EXIF-поворот и сигнализирует о низком разрешении/контрасте.
Угадывание поворота без EXIF, перспективы, обрезка и PDF — будущие расширения.

Для Qwen, DeepSeek и Ollama после OCR выполняется второй запрос к той же модели:
распознанный текст преобразуется в JSON с полями API. Затем работают прежние
нормализация, проверка и согласование значений. Модель не должна дополнять документ
догадками или исправлять номера. При сбое второго этапа остаётся обычный разбор текста,
а в `issues` появляется `structuring_failed`. Paddle использует обычный разбор.
В JSON-конфигурации этап отключается через `structured_extraction: false` у backend;
для resident-сервиса — `PYRUSOCR_STRUCTURED_EXTRACTION=false`.

Запасная модель используется при сбое, неопределённом типе,
пустом результате, пропуске обязательного поля или ошибке проверки.
Разные принятые значения становятся conflict и null; большинство не решает конфликт.
max_attempts ограничивает число проходов, по умолчанию 2.
verify_required=false соответствует согласованному поведению.

## Хранение и тестирование

Новый API не сохраняет снимки или результаты. Multipart-файл закрывается;
временные файлы нативных моделей удаляются при успехе, сбое и тайм-ауте.
Кэши скачанных весов остаются. Старые ручные скрипты по-прежнему пишут *_output;
они не используются API и не входят в автоматические тесты.

```powershell
.\run\run_tests.cmd -q
```

Unit/API-тесты используют синтетические изображения и подменённые модели.
Они не измеряют реальную точность OCR. Для оценки нужен вручную размеченный набор
примеров каждого документа; инструкции в docs/evaluation.md.

.gitignore исключает веса, окружения, реальные документы, результаты, логи и локальный конфиг.
requirements.txt — зависимости API; requirements-dev.txt — тесты;
requirements/ — отдельные модельные окружения и снимки установленных версий.
Снимки версий не заменяют выбор CUDA wheel; development-версия Transformers
также требует точного исходного коммита для полного воспроизведения.

## Документация использованных интерфейсов

- FastAPI: https://fastapi.tiangolo.com/tutorial/request-files/
- Pydantic: https://docs.pydantic.dev/latest/concepts/models/
- Pillow: https://pillow.readthedocs.io/en/stable/reference/ImageOps.html

Источники скачиваемых весов перечислены в models.manifest.json.
Опционально: pip install -r requirements/download.txt, затем
python download_models.py qwen (или deepseek/paddle).
Для воспроизводимости задайте --revision с точным коммитом модели.
Скачивание не запускается автоматически новым API.
Исходный коммит development-версии Transformers Qwen зафиксирован в requirements/qwen.txt.
Описание техники собирается из явно прочитанных марки и модели/коммерческого наименования,
если отдельного описания нет; это отмечается в field_status.reason.

## Ollama / Qwen3.8 27B

????????? runtime ? HTTP-???????: [docs/ollama.md](docs/ollama.md).
?????????: `run\setup_ollama.cmd`; ?????? ???????: `run\run_ollama.cmd`; API ? ????? backend: `run\run_api_ollama.cmd`.
??????? native-????????? ? config.local.json ???????????.
