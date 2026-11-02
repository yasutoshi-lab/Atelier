#!/usr/bin/env bash
# OpenAI 互換サーバー（/v1/images/generations）を起動する
# 使い方: scripts/serve.sh [PORT]   既定 8091
set -euo pipefail
cd "$(dirname "$0")/.."
PORT=${1:-8091}
GGUF=${GGUF:-abenzerps/Qwen-Image-2.1-Uncensored-Quantized/qwen-image-2.1-UC-Q8_0.gguf}
exec .venv/bin/vllm serve Qwen/Qwen-Image-2.1 --omni \
  --host 127.0.0.1 --port "$PORT" \
  --diffusion-quantization-config "{\"method\":\"gguf\",\"gguf_model\":\"${GGUF}\"}" \
  --enable-cpu-offload --no-enable-cuda-graph-decode \
  --vae-use-tiling --max-num-seqs 1
