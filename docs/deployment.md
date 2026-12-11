# PyrusOCR на Ubuntu: два независимых GPU-сервиса

DeepSeek-OCR-2 и Qwen3-VL-8B-Instruct запускаются в отдельных образах.
Каждый контейнер содержит FastAPI, весь пайплайн извлечения полей и Pyrus-маршруты,
но устанавливает зависимости только своей модели. Paddle и Ollama не устанавливаются.
API доступен на портах 8001 (DeepSeek) и 8002 (Qwen) хоста, по умолчанию только на loopback.
Форматы `/v1/recognize`, `/v1/masks`, `/v1/pyrus/preview`, `/v1/pyrus/process` сохранены.

Один процесс Uvicorn загружает модель и tokenizer/processor в lifespan при старте.
Запросы используют те же объекты. Модель остаётся в GPU-памяти до остановки процесса;
перезапуск контейнера означает новую загрузку с диска. HTTP не начинает обслуживаться,
пока инициализация не завершилась. Ошибка загрузки завершает запуск с ошибкой.

Каждый сервис работает с одной моделью. Автоматического fallback между двумя адресами
нет; клиент выбирает сервис. Не отправляйте одну Pyrus-операцию `apply` параллельно
в оба сервиса. Windows-запуск через `run/run_api.cmd` по-прежнему использует старые
subprocess-backend и не меняет способ загрузки существующих локальных окружений.

## Нужен ли Docker

Без Docker приложение можно запустить с двумя virtualenv и двумя systemd-службами.
Постоянную загрузку обеспечивает код resident-backend, а не контейнеризация.
Docker фиксирует окружения моделей и упрощает доставку, обновления и откат.
Контейнеры используют драйвер и GPU хоста; это не виртуальные машины и они не создают
дополнительную VRAM. Kubernetes для этого развёртывания не требуется.

## Требования и ограничения

- Ubuntu x86_64 с NVIDIA GPU, подходящий драйвер, Docker Engine и Compose plugin
  версии 2.24+; NVIDIA Container Toolkit с настроенным Docker runtime.
- DeepSeek: PyTorch 2.6.0 / torchvision 0.21.0 с CUDA 11.8, Transformers 4.46.3.
  Сборка использует eager attention, без компиляции FlashAttention.
- Qwen: PyTorch 2.11.0 / torchvision 0.26.0 с CUDA 12.8, Transformers на закреплённом
  исходном commit из `requirements/qwen.txt`; установлен bitsandbytes для опционального INT8.
  Драйвер сервера должен поддерживать CUDA-runtime обоих образов.
- Место для двух тяжёлых образов, двух наборов весов и предыдущих версий при обновлении.
  Windows `.venv`, `deepseek_env`, `qwen_env` на сервер не копируются.
- Объём VRAM нужно проверить реальным документом. Для Qwen 8B одни только BF16-веса
  составляют приблизительно 16 GB в десятичных единицах; дополнительно нужны vision-активации
  и KV-cache. Это не обещание работы в 16 GB VRAM, особенно вместе с DeepSeek.
- Контейнеры не координируют доступ к одной GPU. Блокировка последовательной обработки
  действует внутри каждого API. Для общей карты с ограниченной памятью начните с одной
  модели; для обеих оставьте запас или назначьте отдельные GPU.
- На старте нет скачивания моделей. Нужен полный локальный snapshot, включая tokenizer,
  конфиги и Python-файлы custom-кода DeepSeek, а не только `.safetensors`.

Инструкции установки для администратора:
[Docker на Ubuntu](https://docs.docker.com/engine/install/ubuntu/),
[NVIDIA Container Toolkit](https://docs.nvidia.com/datacenter/cloud-native/container-toolkit/install-guide.html),
[GPU в Compose](https://docs.docker.com/compose/how-tos/gpu-support/).

После установки Toolkit настройте Docker и проверьте GPU:

```bash
nvidia-smi
sudo nvidia-ctk runtime configure --runtime=docker
sudo systemctl restart docker
docker run --rm --gpus all ubuntu:24.04 nvidia-smi
```

## 1. Подготовка проекта и моделей

```bash
git clone https://github.com/7kooter1st/PyrusOCR.git
cd PyrusOCR
cp .env.example .env
```

Приватный Git-репозиторий потребует авторизации. Можно также доставить только compose,
`.env` и модели, если используются уже опубликованные образы и сборка на сервере не нужна.

Копируйте полные существующие папки моделей на сервер либо скачайте отдельно:

```bash
python3 -m venv .download-env
.download-env/bin/python -m pip install -r requirements/download.txt
.download-env/bin/python download_models.py deepseek
.download-env/bin/python download_models.py qwen
```

По умолчанию downloader использует revisions в `models.manifest.json`, взятые из metadata
существующих локальных snapshots. `--revision COMMIT` явно меняет версию. Зафиксируйте
новую revision в manifest после проверки. Для DeepSeek исполняется custom-код из snapshot
через `trust_remote_code=True`, поэтому используйте доверенную закреплённую версию.
Загрузка в память выполняется с `local_files_only=True`, в образах включён offline-режим.

Укажите папки в `.env`. Веса монтируются только для чтения. Процесс внутри контейнера
работает под UID/GID 10001:10001; этому пользователю нужны права чтения файлов и обхода
каталогов. Если папки нет, Compose сообщает об ошибке, не создавая пустую автоматически.
Окружение `.download-env` добавлено в `.gitignore` и не попадает в Docker context.

## 2. Сборка образов

### Автоматическая публикация ветки с контейнерами

Push ветки `containers/**` запускает `.github/workflows/containers.yml`: сначала тесты,
затем независимые сборки Linux/amd64 для QwenVL и DeepSeek. После успешной сборки каждой
модели её образ публикуется в GitHub Container Registry средствами `GITHUB_TOKEN`
с разрешением `packages: write`. Секреты и веса моделей в образы не включаются.

Для ветки `containers/structured-ocr` публикуются:

```text
ghcr.io/7kooter1st/pyrusocr-qwen:containers-structured-ocr
ghcr.io/7kooter1st/pyrusocr-deepseek:containers-structured-ocr
```

Каждый образ также получает тег `sha-<полный SHA коммита>` для точного выбора версии.
Тег `latest` при публикации этой ветки не изменяется. Ручной запуск workflow доступен
через Actions → Container images → Run workflow с параметром `publish=true`.

После успешной публикации укажите в `.env`:

```dotenv
PYRUSOCR_TAG=containers-structured-ocr
```

Для приватных пакетов предварительно выполните `docker login ghcr.io` под учётной
записью с доступом на чтение пакетов. Затем запустите только нужную модель:

```bash
docker compose --profile qwen pull qwen
docker compose --profile qwen up -d --no-build qwen
# Либо DeepSeek:
docker compose --profile deepseek pull deepseek
docker compose --profile deepseek up -d --no-build deepseek
```

Пути к моделям в `.env` должны указывать на подготовленные полные snapshots на сервере.

### Локальная сборка

Собрать на Ubuntu-сервере или другой Linux/amd64-машине с Docker:

```bash
docker compose --profile deepseek --profile qwen config --quiet
docker compose --profile deepseek build deepseek
docker compose --profile qwen build qwen
```

GPU для сборки не требуется. Сборка проверяет зависимости (`pip check`) и импорт
PyTorch / Transformers. Реальная загрузка весов и распознавание требуют GPU.
`.dockerignore` разрешает только код, необходимые requirements, mapping Pyrus и файлы
сборки: документы, веса, локальные конфиги, окружения и Git-история не передаются builder.

Альтернатива: GitHub → Actions → **Container images** → **Run workflow**.
Без `publish` workflow проверяет сборку обоих Linux-образов. С `publish=true` публикует:

```text
ghcr.io/7kooter1st/pyrusocr-deepseek:sha-<полный SHA коммита>
ghcr.io/7kooter1st/pyrusocr-qwen:sha-<полный SHA коммита>
```

При запуске workflow на `main` также обновляется `latest`. Для сервера лучше указать
конкретный `sha-...` в `PYRUSOCR_TAG`. Образы появляются в GitHub Packages, доступ пакета
проверьте отдельно и оставьте приватным. Запуск этого workflow не развёртывает приложение.

Для скачивания приватных пакетов используйте PAT classic с `read:packages`, имеющий доступ
к пакетам, и `docker login ghcr.io -u 7kooter1st --password-stdin`. Передавайте токен через
stdin из менеджера секретов; не записывайте его в shell-команду, Git или Dockerfile.
Затем, например:

```bash
docker compose --profile deepseek pull deepseek
docker compose --profile qwen pull qwen
```

Подробнее: [авторизация GHCR](https://docs.github.com/en/packages/working-with-a-github-packages-registry/working-with-the-container-registry).

## 3. Выбор GPU и режима Qwen

В `.env`:

```dotenv
DEEPSEEK_GPU=0
QWEN_GPU=0
QWEN_8BIT=false
QWEN_MAX_PIXELS=1048576
QWEN_MAX_NEW_TOKENS=4096
```

Одинаковый номер GPU означает общую физическую карту, без разделения VRAM и без общей
блокировки. Для двух карт укажите, например, `DEEPSEEK_GPU=0`, `QWEN_GPU=1`.
Внутри каждого контейнера выбранная карта видна как `cuda:0`.

`QWEN_8BIT=true` включает INT8 для языковых слоёв; visual/lm_head сохраняют исходную
точность. Это уменьшает весовую память, но не гарантирует размещение обеих моделей.
Автоматического CPU-offload нет: если памяти недостаточно, запуск завершается ошибкой.
Ограничение пикселей уменьшает vision-нагрузку и может ухудшить чтение мелкого текста;
проверьте качество на ваших документах. `MAX_NEW_TOKENS` ограничивает длину ответа Qwen.
У DeepSeek параметры генерации задаёт закреплённый custom-код модели.

## 4. Запуск и проверка

Начните с одного сервиса:

```bash
docker compose --profile deepseek up -d --no-build deepseek
docker compose logs -f deepseek
curl --fail http://127.0.0.1:8001/ready
curl --fail -F 'file=@test.png' -F 'document_type=sts' http://127.0.0.1:8001/v1/recognize
```

Затем отдельно проверьте Qwen (остановка DeepSeek освобождает его память):

```bash
docker compose stop deepseek
docker compose --profile qwen up -d --no-build qwen
docker compose logs -f qwen
curl --fail http://127.0.0.1:8002/ready
curl --fail -F 'file=@test.png' -F 'document_type=sts' http://127.0.0.1:8002/v1/recognize
```

Обе модели, после проверки запаса VRAM:

```bash
docker compose --profile deepseek --profile qwen up -d --no-build
docker compose --profile deepseek --profile qwen ps
```

Первый запуск ждёт чтения весов с диска; `/ready` возвращает 200 только после загрузки.
`/health` — liveness, сам по себе не подтверждает готовность модели.
Повторите распознавание дважды: лог `Model loaded and ready` должен появиться один раз
за жизнь процесса, а второй запрос не должен заново читать веса. Первый inference всё
равно может быть медленнее из-за инициализации CUDA и её кешей.

Документы и промежуточные файлы находятся в `/tmp` на tmpfs и удаляются после запроса,
включая ошибку. tmpfs использует RAM, при наличии swap данные могут попадать в swap.
Не включайте access-log с параметрами документов. Upstream DeepSeek вызывается без
потоковой печати OCR-текста (`eval_mode=True`) и без сохранения аннотаций. Этот режим
отличается от прежнего streaming-пути в native worker; качество нужно проверить на GPU.

`--workers 1` обязателен: каждый дополнительный процесс загружает свою копию модели.
Внутри сервиса запросы на распознавание идут последовательно; при занятости API
возвращает существующий 503 `busy`. Очереди заданий нет.
Resident-вызов не может быть принудительно прерван через subprocess timeout: старое поле
`timeout` действует только для subprocess-backend. HTTP-timeout клиента не останавливает
генерацию. Для зависшего CUDA-процесса требуется перезапуск соответствующего сервиса;
Docker healthcheck помечает состояние, но сам не перезапускает просто `unhealthy` контейнер.

## Pyrus и доступ к API

Pyrus-маршруты есть в обоих сервисах. При необходимости создайте игнорируемый Git файл
`.env.pyrus` с `PYRUS_TASK_ID`, `PYRUS_LOGIN` / `PYRUS_SECURITY_KEY` либо
`PYRUS_ACCESS_TOKEN` и требуемыми URL; полный контракт — в [Pyrus README](../api/pyrus/README.md).
Compose подхватывает этот необязательный файл, значения не встраиваются в образ.
Меняйте права файла так, чтобы читать его мог только администратор службы.
Для распознавания через `/v1/recognize` Pyrus-авторизация не нужна.

API по-прежнему не имеет собственной авторизации. Порты хоста привязаны к 127.0.0.1.
Для удалённых клиентов используйте VPN / SSH-туннель либо reverse proxy с HTTPS и
авторизацией. Не открывайте порты напрямую в интернет, особенно Pyrus apply-маршрут.
Автоматические TLS, домен и аутентификация в эту конфигурацию не включены.

## Обновление и откат

Сохраните SHA текущего образа. После публикации новой версии измените `PYRUSOCR_TAG`
в `.env`, выполните `pull` и `up -d --no-build` для нужного сервиса. Модели подключены
снаружи и не скачиваются при обновлении приложения. Для отката верните предыдущий tag
и пересоздайте сервис. На одной GPU при обновлении будет перерыв на загрузку модели.
`restart: unless-stopped` обеспечивает запуск после перезагрузки сервера, если служба
Docker включена. Остановленные вручную сервисы сами не запускаются.

## Приёмка на целевом сервере

### Структурирование OCR-текста

По умолчанию Qwen и DeepSeek после OCR передают распознанный текст той же загруженной
модели для получения JSON по маскам API. Веса повторно не загружаются. Qwen использует
текстовый запрос; DeepSeek повторно получает исходное изображение вместе с OCR-текстом,
поскольку используется его интерфейс `infer`. Это дополнительная генерация и увеличение
времени запроса. Для Ollama второй этап также использует тот же model tag и JSON-режим.
Pyrus preview/apply получают поля через тот же pipeline, дополнительных вызовов Pyrus нет.

Чтобы применить локально изменённый код при Docker-развёртывании, перенесите изменения
на сервер и из корня проекта пересоберите нужный сервис:

```bash
docker compose --profile qwen up -d --build qwen
# Для DeepSeek:
docker compose --profile deepseek up -d --build deepseek
```

При запуске через `run/start_native_linux.sh` обновите файлы и перезапустите существующий
процесс службы. Новые веса и отдельная модель не требуются.
Для отключения установите в `.env` `PYRUSOCR_STRUCTURED_EXTRACTION=false` и пересоздайте
Docker-сервис; при native-запуске задайте эту переменную в окружении службы.
Для JSON-конфига используется `structured_extraction: false` внутри нужного backend.

Проверьте документ, на котором раньше возвращалось мало полей, и Pyrus preview.
`issues[].code=structuring_failed` означает, что JSON-этап не удался и сработал прежний
разбор текста. Успешный второй этап не гарантирует точность распознанных реквизитов.

### Проверки GPU

Успешная сборка образа и unit-тесты не подтверждают CUDA-совместимость и качество OCR.
Перед эксплуатацией проверьте каждую модель на GPU: запуск и `/ready`, два запроса без
повторной загрузки, распознавание реального образца, VRAM в `nvidia-smi`, INT8 при его
использовании, восстановление после перезапуска и работу обеих моделей одновременно.
Сначала используйте синтетические/обезличенные документы и Pyrus preview.
