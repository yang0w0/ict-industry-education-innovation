#!/usr/bin/env bash
set -euo pipefail
base="$(cd -- "$(dirname -- "$0")" && pwd)"
export CUDA_VISIBLE_DEVICES="${CUDA_VISIBLE_DEVICES:-0}"
export HF_HUB_OFFLINE=1
export XDG_CACHE_HOME="$base/.cache"
model_dir="${MODEL_DIR:-$base/models/Qwen3.6-27B-GPTQ-Int4}"
exec "$base/.venv/bin/vllm" serve "$model_dir" \
  --served-model-name "${SERVED_MODEL_NAME:-$(basename "$model_dir")}" \
  --host 127.0.0.1 --port "${PORT:-8000}" \
  --tensor-parallel-size 1 --language-model-only --max-model-len "${MAX_MODEL_LEN:-32768}" \
  --gpu-memory-utilization "${GPU_MEMORY_UTILIZATION:-0.90}" \
  --max-cudagraph-capture-size "${MAX_CUDAGRAPH_CAPTURE_SIZE:-64}" \
  --reasoning-parser qwen3 "$@"
