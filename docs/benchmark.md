# Пакетный тест ocr_dataset_20

Из D:\AI:

```powershell
.\.venv\Scripts\python.exe benchmark_dataset.py
```

Порядок: Paddle → DeepSeek OCR → Qwen3-VL-8B → Gemma (LM Studio) → Qwen3.8 (LM Studio).
Каждая нативная модель загружается один раз на весь набор и работает в собственном
существующем окружении. Модели выполняются последовательно, освобождая GPU между этапами.
LM Studio выгружает предыдущую модель перед загрузкой следующей.

Результаты: benchmark_output/ocr_dataset_20/<model>/<image>/:
- raw.txt — исходный распознанный текст;
- artifacts/ — исходные артефакты нативной модели;
- ocr.json — время, статус, ошибка при наличии;
- api_result.json — заполнение маски общим пайплайном по уже распознанному тексту;
- truth_matches.json — диагностическое присутствие эталонных значений в OCR-тексте.

summary.json и report.md — общий отчёт. Среднее время не включает загрузку модели.
Сопоставление эталона по присутствию текста не является точностью извлечения полей:
оно не проверяет привязку значения к нужному реквизиту и не оценивает ложные заполнения.
Для технического сравнения моделей используется задача полного OCR, а не отдельный
структурированный prompt API для LM Studio. DeepSeek использует markdown prompt.
Маски формируются вторым этапом без повторного вызова модели.

Отдельный запуск:

```powershell
.\.venv\Scripts\python.exe benchmark_dataset.py --models paddle deepseek
```

Возобновление пропускает сохранённые результаты. Для повторения только ошибок:

```powershell
.\.venv\Scripts\python.exe benchmark_dataset.py --models gemma qwen38 --retry-errors
```

Перестроение отчёта без распознавания: --summarize-only.
--timeout задаёт максимальное время без завершённых снимков для нативного worker,
а для LM Studio — тайм-аут загрузки модели и каждого HTTP-запроса; по умолчанию 1800 секунд.

Снимки набора, архив и результаты исключены из Git.
Хранение результатов разрешено для этого тестового запуска и отделено от режима API,
который по-прежнему не сохраняет снимки и результаты обработки.


## Optional Qwen int8 benchmark

Install `requirements/qwen-8bit.txt` in `qwen_env`, then run:

```powershell
.\.venv\Scripts\python.exe benchmark_dataset.py --models qwen --qwen-8bit
```

Language-model linear weights use bitsandbytes int8; vision and lm_head retain
source precision. Checkpoints record `quantization`. Existing successful
checkpoints are reused: use a separate `--output` directory to compare precision
modes without mixing results. Model loading time is separate from image time.

`field_evaluation.json` compares normalized API fields with unambiguous reference
fields. The report separates correct accepted values, wrong accepted values and
missing expected values. Raw-text presence is a diagnostic, not field accuracy.
