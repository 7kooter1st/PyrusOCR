# API AutoDocOCR

Реализация: `../autodococr/api.py`, контракты: `../autodococr/contracts.py`, маски: `../autodococr/masks.py`.
Запуск из корня: `run\run_api.cmd`. Swagger: http://127.0.0.1:8000/docs.

## Файлы

- `schemas/` — существующий OpenAPI и JSON Schema OCR API.
- `test_api/` — шесть полученных YAML-запросов внешнего API.
- `test.7z` — полученный архив, сохранён без распаковки.
- `результаты json.docx` — полученный документ с результатами.

Исходные YAML, архив и DOCX содержат частные материалы и хранятся только локально, вне Git. В репозитории находятся подготовленные примеры и коллекции без секретов в `pyrus/`.

Интеграция Pyrus: [настройка, режимы и примеры](pyrus/README.md). Исходные YAML сохранены как справочные материалы.

## Запрос

```powershell
curl.exe http://127.0.0.1:8000/v1/recognize `
  -F "file=@D:/path/document.jpg" `
  -F 'required_fields=["vin_pin","manufacture_year"]'
```

multipart/form-data:
- file: один JPEG, PNG, WEBP, BMP или одностраничный TIFF;
- required_fields: JSON-массив ключей общей маски, по умолчанию [];
- document_type: необязательная подсказка pts/epts/sts/psm/passport. Клиент отвечает за её правильность.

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
