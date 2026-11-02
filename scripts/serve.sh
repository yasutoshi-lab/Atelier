#!/usr/bin/env bash
# OpenAI 互換サーバー（/v1/images/generations）を起動する。
# 量子化とオフロード方式は scripts/autoconfig.py が端末の VRAM・RAM から選ぶ。
# 固定したいときは環境変数 QWEN_QUANT（BF16 / Q8_0 / Q6_K / Q5_K_M / Q4_K_M / Q4_0）と
# QWEN_OFFLOAD（none / te-layer / full-layer）を設定する。
# 使い方: scripts/serve.sh [PORT]   既定 8091
set -euo pipefail
cd "$(dirname "$0")/.."
PORT=${1:-8091}

CFG=$(.venv/bin/python scripts/autoconfig.py --env)   # 検出・選択に失敗したらここで止まる
eval "$CFG"
GGUF=${GGUF:-abenzerps/Qwen-Image-2.1-Uncensored-Quantized/${GGUF_FILE}}
echo "[serve] quant=${QUANT} offload=${OFFLOAD} gguf=${GGUF}" >&2

# リポジトリ名を渡すと BF16 の DiT（約 14GB）まで取りにいくので、キャッシュ内のパスを渡す
BASE=$(.venv/bin/python -c 'from huggingface_hub import snapshot_download as s; print(s("Qwen/Qwen-Image-2.1", ignore_patterns=["transformer/*.safetensors","assets/*"], local_files_only=True))')

ARGS=(--host 127.0.0.1 --port "$PORT"
  --diffusion-quantization-config "{\"method\":\"gguf\",\"gguf_model\":\"${GGUF}\"}"
  --vae-use-tiling --max-num-seqs 1)
[[ -n "$OFFLOAD_CONFIG" ]] && ARGS+=(--diffusion-offload-config "$OFFLOAD_CONFIG")
exec .venv/bin/vllm serve "$BASE" --omni --served-model-name Qwen/Qwen-Image-2.1 "${ARGS[@]}"
