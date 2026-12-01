#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")/.."
model="${1:-}"
case "$model" in
  deepseek) runtime=deepseek_env; weights="$PWD/models/DeepSeek-OCR-2-T4"; port=8001 ;;
  qwen) runtime=qwen_env; weights="$PWD/models/Qwen3-VL-8B-Instruct"; port=8002 ;;
  *) printf 'Usage: bash run/start_native_linux.sh deepseek|qwen\n' >&2; exit 2 ;;
esac
if [[ ! -x "$runtime/bin/python" || ! -d "$weights" ]]; then
  printf 'Missing environment or model: %s %s\n' "$runtime" "$weights" >&2
  exit 1
fi
export PYRUSOCR_MODEL_KIND="$model" PYRUSOCR_MODEL_PATH="$weights"
export HF_HUB_OFFLINE=1 TRANSFORMERS_OFFLINE=1 PYTHONUNBUFFERED=1
export PYRUSOCR_QWEN_8BIT="${PYRUSOCR_QWEN_8BIT:-true}"
export PYRUSOCR_QWEN_MAX_PIXELS="${PYRUSOCR_QWEN_MAX_PIXELS:-1048576}"
exec "$runtime/bin/python" -m uvicorn autodococr.resident_app:create_resident_app --factory --host 127.0.0.1 --port "$port" --workers 1 --no-access-log
