#!/usr/bin/env bash
# HuggingFace のデフォルトキャッシュ（~/.cache/huggingface/hub）へ必要なファイルを取得する。
#  - GGUF（transformer のみ）: abenzerps/Qwen-Image-2.1-Uncensored-Quantized の Q8_0
#  - それ以外（text encoder / VAE / scheduler / tokenizer / 各 config）: Qwen/Qwen-Image-2.1
#    ベースの transformer 重み（BF16・約 14GB）は GGUF で置き換えるため取得しない
# HF_HOME / HF_HUB_CACHE を設定していないことが前提（設定するとキャッシュ先が変わる）
set -euo pipefail
cd "$(dirname "$0")/.."
HF=.venv/bin/hf
GGUF_REPO=abenzerps/Qwen-Image-2.1-Uncensored-Quantized
GGUF_FILE=${GGUF_FILE:-qwen-image-2.1-UC-Q8_0.gguf}
BASE_REPO=Qwen/Qwen-Image-2.1

"$HF" download "$GGUF_REPO" "$GGUF_FILE" README.md SHA256SUMS
"$HF" download "$BASE_REPO" --exclude "transformer/*.safetensors" --exclude "assets/*"

# GGUF を配布元の SHA256SUMS と照合する
SNAP=$("$HF" download "$GGUF_REPO" SHA256SUMS --quiet | xargs dirname)
( cd "$SNAP" && grep " ${GGUF_FILE}\$" SHA256SUMS | sha256sum -c - )
