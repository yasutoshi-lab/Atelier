#!/usr/bin/env bash
# HuggingFace のキャッシュ（既定 ~/.cache/huggingface/hub）へ必要なファイルを取得する。
#  - GGUF（DiT）: scripts/autoconfig.py が端末の VRAM・RAM に合わせて選んだ量子化を 1 つ。
#    既定は Turbo 版（yasutoshi-lab/Qwen-Image-2.1-Turbo-GGUF のリビジョン 90c6664 の transformer/DiT-*.gguf。#81）。
#    QWEN_MODEL=uc で UC 版（abenzerps/Qwen-Image-2.1-Uncensored-Quantized のリビジョン 7959e65）。
#    どちらもコミットに固定する（配布元の差し替えで壊れないように。#5）
#  - text encoder の GGUF（autoconfig.py が TE を GGUF にする組み合わせを選んだとき。QWEN_TE_QUANT で固定もできる。Turbo 版のみ）:
#    text_encoder/TE-*.gguf。選び方は QWEN_MODE（accuracy / balance。既定 balance）の予算による（#103）
#  - それ以外（text encoder / VAE / scheduler / tokenizer / 各 config）: Qwen/Qwen-Image-2.1
#    ベースの BF16 の DiT（約 14GB）は GGUF で置き換えるため取得しない。text encoder の GGUF を使うときも、
#    ビジョン部と設定はここから読むので、text encoder（BF16）は取得する
# 量子化を固定したいときは QWEN_QUANT=Q4_K_M のように指定する。
# HF_HUB_DISABLE_XET=1 を付けると xet を使わず HTTP で取得する（xet で止まる回線向け）。
set -euo pipefail
cd "$(dirname "$0")/.."
HF=.venv/bin/hf
BASE_REPO=Qwen/Qwen-Image-2.1
CFG=$(.venv/bin/python scripts/autoconfig.py --env)   # 検出・選択に失敗したらここで止まる
eval "$CFG"
GGUF_REV=$GGUF_REVISION
FILES=("$GGUF_FILE")
[[ -n ${TE_GGUF_FILE:-} ]] && FILES+=("$TE_GGUF_FILE")
echo "[download] mode=${RUN_MODE} model=${MODEL} quant=${QUANT}（${GGUF_FILE}）offload=${OFFLOAD}${TE_QUANT:+ text_encoder=${TE_QUANT}（${TE_GGUF_FILE}）}"

"$HF" download "$GGUF_REPO" "${FILES[@]}" README.md SHA256SUMS --revision "$GGUF_REV"
"$HF" download "$BASE_REPO" --exclude "transformer/*.safetensors" --exclude "assets/*"

# GGUF を配布元の SHA256SUMS と照合する
SNAP=$("$HF" download "$GGUF_REPO" SHA256SUMS --revision "$GGUF_REV" --quiet | xargs dirname)
for f in "${FILES[@]}"; do
  ( cd "$SNAP" && grep " ${f}\$" SHA256SUMS | sha256sum -c - )
done
