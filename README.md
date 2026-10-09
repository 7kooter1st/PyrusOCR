# AutoDocOCR

## Клонирование репозитория

```powershell
git clone git@github.com:7kooter1st/AutoDocOCR.git
cd AutoDocOCR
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
.\run_api.cmd
```

API: http://127.0.0.1:8000, Swagger: http://127.0.0.1:8000/docs.
API тестовый, без авторизации, запускается только на loopback.
Один процесс / один worker: блокировка защищает переключение GPU-моделей.
При занятости возвращается 503 с кодом busy, очереди в первой версии нет.

Если venv создался без pip:
`python -m pip --python .venv/Scripts/python.exe install -r requirements-dev.txt`.
В ограниченном окружении задайте TEMP и TMP в доступный локальный каталог `.tmp`.

## Модели

По умолчанию используется существующий LM Studio model ID `gemma4-ocr`.
LM Studio должен быть запущен с доступной vision-моделью и HTTP API на порту 1234.
`config.example.json` задаёт порядок Gemma, затем Qwen; это пример, не автоматическая
гарантия доступности обеих моделей. Настройки читаются из AUTODOCOCR_CONFIG.
`run_api.cmd` автоматически использует config.local.json, если файл существует.

Для явного переключения добавьте в каждый LM Studio backend:

```json
{
  "switch_model": "google/gemma-4-26b-a4b@q8_0",
  "lms_executable": "C:/Users/max-p/.lmstudio/bin/lms.exe"
}
```

Ключ Qwen из существующего скрипта: `qwen/qwen3.8-27b@q8_0`.
Эти идентификаторы перенесены из проекта; модели должны быть скачаны заранее.
Переключение выгружает модели LM Studio: не используйте тот же сервер параллельно
в других приложениях. Без switch_model адаптер только вызывает указанный model ID.

`config.native.example.json` подключает существующие окружения Qwen и Paddle.
Для DeepSeek: kind=deepseek, python=путь к deepseek_env/Scripts/python.exe,
model_path=путь к models/DeepSeek-OCR-2, device=cuda.
Тяжёлые зависимости изолированы; API-окружению не нужны torch/transformers/paddle.
Нативный worker загружает модель на каждый проход: это стартовая интеграция,
для скорости следующая оптимизация — отдельный долгоживущий worker.
Paddle может скачивать свой кэш моделей при первом запуске.

## Запрос

```powershell
curl.exe http://127.0.0.1:8000/v1/recognize `
  -F "file=@D:/path/document.jpg" `
  -F 'required_fields=["vin_pin","manufacture_year"]'
```

multipart/form-data:
- file: один JPEG, PNG, WEBP, BMP или одностраничный TIFF;
- required_fields: JSON-массив ключей общей маски, по умолчанию [];
- document_type: необязательная подсказка pts/epts/sts. Клиент отвечает за её правильность.

GET /v1/masks: пустые маски и словарь полей.
GET /health: состояние API и список настроенных адаптеров; не проверяет готовность GPU/моделей.
Схемы масок и полный OpenAPI сохранены в schemas/.

## Результат

- vehicle: полная общая маска, неизвестные значения null;
- document: маска соответствующего документа, либо null при неопределённом типе;
- field_status и document_field_status: статус, исходное значение, модель-источник, причина;
- requirements_met: выполнены ли требования конкретного запроса;
- missing_required_fields: обязательные поля без принятого значения;
- issues: ошибки и предупреждения;
- attempts: вызванные модели; duration_ms: время распознавания и проверки.

processed: поддерживаемый документ, есть данные, требования выполнены и нет
неразрешённых ошибок полей. Не означает гарантированную достоверность OCR.
partial: часть данных получена или обработка выполнена, но есть проблемы.
rejected: тип документа не определён либо модели конфликтуют по типу.
Завершённая обработка возвращает HTTP 200 даже при partial/rejected.

Статусы полей: extracted, unknown, not_present, unreadable, invalid, conflict.
Пропущенное моделью поле считается unknown, а не not_present.
not_present появляется только при явном значении «отсутствует» и аналогах.
VIN/PIN — одно поле. Универсальная проверка не навязывает PIN длину VIN и
не исправляет O/0, I/1 или кириллические символы.
Мощности в кВт и л.с. разделены. Неизвестные единицы не угадываются.
Комбинированные реквизиты make_model и engine_make_type сохраняются в маске документа;
марка и модель не разделяются по догадке.

Ошибки запроса: 400 empty_file; 413 file_too_large/request_too_large/image_too_large;
415 unsupported_format/invalid_image/multiple_frames; 422 invalid_options/invalid_request;
503 busy/recognition_unavailable. Формат: {"error":{"code":"...","message":"..."}}.

## Пайплайн

ImagePreprocessor → classifier → adapter → extractor → normalizer → validator → response.
Классификация выполняется по OCR-тексту/ответу vision-модели: отдельный предварительный
классификатор изображений пока не обучен. Изображение обрабатывается целиком.
Подготовка учитывает EXIF-поворот и сигнализирует о низком разрешении/контрасте.
Угадывание поворота без EXIF, перспективы, обрезка и PDF — будущие расширения.

Основная модель вызывается один раз. Запасная — при сбое, неопределённом типе,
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
.\run_tests.cmd -q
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
- LM Studio: https://lmstudio.ai/docs/developer/openai-compat/chat-completions
- Pillow: https://pillow.readthedocs.io/en/stable/reference/ImageOps.html

Источники скачиваемых весов перечислены в models.manifest.json.
Опционально: pip install -r requirements/download.txt, затем
python download_models.py qwen (или deepseek/paddle).
Для воспроизводимости задайте --revision с точным коммитом модели.
Скачивание не запускается автоматически новым API.
Исходный коммит development-версии Transformers Qwen зафиксирован в requirements/qwen.txt.
Описание техники собирается из явно прочитанных марки и модели/коммерческого наименования,
если отдельного описания нет; это отмечается в field_status.reason.
