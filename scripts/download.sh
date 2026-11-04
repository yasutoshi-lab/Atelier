#!/usr/bin/env bash
# HuggingFace のキャッシュ（既定 ~/.cache/huggingface/hub）へ必要なファイルを取得する。
#  - GGUF（DiT のみ）: abenzerps/Qwen-Image-2.1-Uncensored-Quantized のリビジョン 7959e65 から、
#    scripts/autoconfig.py が端末の VRAM・RAM に合わせて選んだ量子化を 1 つ。
#    配布元の main は Turbo 版に差し替わっているので、UC 版が残るコミットに固定する（#5）
#  - それ以外（text encoder / VAE / scheduler / tokenizer / 各 config）: Qwen/Qwen-Image-2.1
#    ベースの BF16 の DiT（約 14GB）は GGUF で置き換えるため取得しない
# 量子化を固定したいときは QWEN_QUANT=Q4_K_M のように指定する。
# HF_HUB_DISABLE_XET=1 を付けると xet を使わず HTTP で取得する（xet で止まる回線向け）。
set -euo pipefail
cd "$(dirname "$0")/.."
HF=.venv/bin/hf
BASE_REPO=Qwen/Qwen-Image-2.1
read -r GGUF_REPO GGUF_REV < <(.venv/bin/python -c 'import sys; sys.path.insert(0, "scripts"); import autoconfig as a; print(a.GGUF_REPO, a.GGUF_REVISION)')

CFG=$(.venv/bin/python scripts/autoconfig.py --env)   # 検出・選択に失敗したらここで止まる
eval "$CFG"
echo "[download] quant=${QUANT}（${GGUF_FILE}）offload=${OFFLOAD}"

"$HF" download "$GGUF_REPO" "$GGUF_FILE" README.md SHA256SUMS --revision "$GGUF_REV"
"$HF" download "$BASE_REPO" --exclude "transformer/*.safetensors" --exclude "assets/*"

# GGUF を配布元の SHA256SUMS と照合する
SNAP=$("$HF" download "$GGUF_REPO" SHA256SUMS --revision "$GGUF_REV" --quiet | xargs dirname)
( cd "$SNAP" && grep " ${GGUF_FILE}\$" SHA256SUMS | sha256sum -c - )
