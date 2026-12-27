# PyrusOCR

Сервис получает задачу Pyrus по ID, читает изображения и PDF, распознаёт паспорт РФ, ПТС, ЭПТС, СТС и ПСМ. В режиме `preview` показывает план изменений, в `apply` записывает согласованные поля одним комментарием. Ошибка одной страницы не мешает записать независимые данные.

## Развёртывание

Нужны Linux x86-64, Docker Compose v2 с поддержкой GPU, NVIDIA Container Toolkit, доступ к GHCR и локальные веса Qwen3-VL-8B-Instruct. На чистом сервере выполните

```bash
git clone -b containers/production https://github.com/7kooter1st/PyrusOCR.git
cd PyrusOCR
cp -n .env.example .env
cp -n .env.pyrus.example .env.pyrus
chmod 600 .env.pyrus
```

В `.env` укажите каталог весов в `QWEN_MODELS_DIR` и номер GPU в `QWEN_GPU`. В `.env.pyrus` заполните `PYRUS_LOGIN`, `PYRUS_SECURITY_KEY` и отдельный секрет `PYRUSOCR_QUEUE_TOKEN`. Для закрытых образов выполните `docker login ghcr.io`. Сверьте [сопоставление полей](api/pyrus/field_mapping.json) с формой Pyrus до сборки.

```bash
docker compose --profile qwen pull
docker compose --profile qwen up -d --no-build --wait --wait-timeout 1200
curl -fsS http://127.0.0.1:8002/ready
```

Для сборки из исходников вместо загрузки образов выполните `docker compose --profile qwen build`. После остановки запускайте сервисы командой `docker compose --profile qwen start`.

## Проверка без записи

Базовый адрес — `http://127.0.0.1:8002`. В Postman выберите Bearer Token со значением `PYRUSOCR_QUEUE_TOKEN`. Отправьте `POST /v1/pyrus/process/async` с ID тестовой задачи.

```json
{"task_id": 101, "mode": "preview", "save_result": true}
```

Получите отчёт через `GET /v1/jobs/{job_id}` с той же авторизацией. Проверьте `result.files[].pages` и `result.combined_request`. По умолчанию асинхронный запрос **выполняет запись**, если пропустить `mode`. Отчёт доступен один час. Redis хранит очередь и отчёты в памяти. Не публикуйте порт API напрямую во внешней сети.
