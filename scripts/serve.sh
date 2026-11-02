#!/usr/bin/env bash
# OpenAI 互換サーバー（/v1/images/generations）を起動する
# 使い方: scripts/serve.sh [PORT]   既定 8091
set -euo pipefail
cd "$(dirname "$0")/.."
PORT=${1:-8091}
GGUF=${GGUF:-abenzerps/Qwen-Image-2.1-Uncensored-Quantized/qwen-image-2.1-UC-Q8_0.gguf}
# リポジトリ名を渡すと BF16 transformer（約 14GB）まで取りにいくので、キャッシュ内のパスを渡す
BASE=$(.venv/bin/python -c 'from huggingface_hub import snapshot_download as s; print(s("Qwen/Qwen-Image-2.1", ignore_patterns=["transformer/*.safetensors","assets/*"], local_files_only=True))')
exec .venv/bin/vllm serve "$BASE" --omni --served-model-name Qwen/Qwen-Image-2.1 \
  --host 127.0.0.1 --port "$PORT" \
  --diffusion-quantization-config "{\"method\":\"gguf\",\"gguf_model\":\"${GGUF}\"}" \
  --diffusion-offload-config '{"mode":"layer","components":["text_encoder"]}' \
  --vae-use-tiling --max-num-seqs 1
