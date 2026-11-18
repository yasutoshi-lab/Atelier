#!/usr/bin/env bash
# HuggingFace のキャッシュ（既定 ~/.cache/huggingface/hub）へ必要なファイルを取得する。
# モデル種別は --model-type（環境変数 ATELIER_MODEL_TYPE）で選ぶ。qwen（Qwen-Image-2.1。既定）・minimax（MiniMax-H3-Image。#136）・minimax-video（MiniMax-H3。#160）。
#  - GGUF（DiT）: scripts/autoconfig.py が端末の VRAM・RAM に合わせて選んだ量子化を 1 つ。
#    既定は Turbo 版（yasutoshi-lab/Qwen-Image-2.1-Turbo-GGUF のリビジョン 90c6664 の transformer/DiT-*.gguf。#81）。
#    QWEN_MODEL=uc で UC 版（abenzerps/Qwen-Image-2.1-Uncensored-Quantized のリビジョン 7959e65）。
#    どちらもコミットに固定する（配布元の差し替えで壊れないように。#5）
#  - text encoder の GGUF（autoconfig.py が TE を GGUF にする組み合わせを選んだとき。QWEN_TE_QUANT で固定もできる。Turbo 版のみ）:
#    text_encoder/TE-*.gguf。選び方は QWEN_MODE（accuracy / balance。既定 balance）の予算による（#103）
#  - TE のビジョン部（text_encoder/mmproj-F16.gguf）と VAE（vae/）: Turbo 版は GGUF のリポジトリから取得する
#    minimax は yasutoshi-lab/MiniMax-H3-Image-GGUF（リビジョン 2d29043。#89。予算に収まる組では TE の残層も。#153）
#  - 設定類（scheduler / tokenizer（processor）/ 各 config）: qwen は Qwen/Qwen-Image-2.1、
#    minimax は MiniMaxAI/MiniMax-H3-Image（リビジョン 5f90473。DiT・TE・VAE の重みは取らない）
#    Turbo 版は重みを GGUF のリポジトリで完結させるので、ここからは設定類（約 16 MB）だけを取得する。
#    UC 版は TE の GGUF と VAE が無いので、text encoder（BF16）と VAE もここから取得する。
#    どちらもベースの BF16 の DiT（約 14GB）は GGUF で置き換えるため取得しない
#  - minimax-video（MiniMax-H3。#160）は、GGUF を yasutoshi-lab/MiniMax-H3-GGUF（リビジョン abf0cfd）から、動画の VAE の重み
#    （vae/source/model.safetensors、10.4 GB）も含めて取る。MiniMaxAI/MiniMax-H3（リビジョン 0919fb6）からは FL2VA/ の設定類・
#    同梱の VAE のコード・音声の VAE（0.6 GB）だけを取る。同梱のコードはサーバーが読み込んで実行する（--trust-remote-code）
# 量子化を固定したいときは QWEN_QUANT=Q4_K_M のように指定する。
# HF_HUB_DISABLE_XET=1 を付けると xet を使わず HTTP で取得する（xet で止まる回線向け）。
# 使い方: scripts/download.sh [--model-type qwen|minimax|minimax-video]
set -euo pipefail
cd "$(dirname "$0")/.."
case "${1:-}" in
  --model-type) export ATELIER_MODEL_TYPE=${2:-} ;;
  --model-type=*) export ATELIER_MODEL_TYPE=${1#--model-type=} ;;
  "") ;;
  *) echo "不明な引数: $1（使い方: scripts/download.sh [--model-type qwen|minimax|minimax-video]）" >&2; exit 2 ;;
esac
HF=.venv/bin/hf
CFG=$(.venv/bin/python scripts/autoconfig.py --env)   # 検出・選択に失敗したらここで止まる
eval "$CFG"
GGUF_REV=$GGUF_REVISION
FILES=("$GGUF_FILE")
[[ -n ${TE_GGUF_FILE:-} ]] && FILES+=("$TE_GGUF_FILE")
# MiniMax-H3-Image の TE の残層（説明文・翻訳に使う。予算に収まる組だけ。#153）
[[ -n ${TE_TAIL_FILE:-} ]] && FILES+=("$TE_TAIL_FILE")
read -r -a SHARED <<<"${SHARED_FILES:-}"
FILES+=("${SHARED[@]}")
read -r -a IGNORE <<<"$BASE_IGNORE"
EXCLUDES=()
for pat in "${IGNORE[@]}"; do EXCLUDES+=(--exclude "$pat"); done
echo "[download] mode=${RUN_MODE} model_type=${MODEL_TYPE} model=${MODEL} quant=${QUANT}（${GGUF_FILE}）offload=${OFFLOAD}${TE_QUANT:+ text_encoder=${TE_QUANT}（${TE_GGUF_FILE}）}"

"$HF" download "$GGUF_REPO" "${FILES[@]}" README.md SHA256SUMS --revision "$GGUF_REV"
"$HF" download "$BASE_REPO" "${EXCLUDES[@]}" ${BASE_REVISION:+--revision "$BASE_REVISION"}

# GGUF を配布元の SHA256SUMS と照合する
SNAP=$("$HF" download "$GGUF_REPO" SHA256SUMS --revision "$GGUF_REV" --quiet | xargs dirname)
# 重み（.gguf・.safetensors）は必ず照合する。SHA256SUMS に無い設定ファイル（MiniMax-H3-Image の vae/config.json）は飛ばす
for f in "${FILES[@]}"; do
  if ! grep -q " ${f}\$" "$SNAP/SHA256SUMS"; then
    case $f in
      *.gguf|*.safetensors) echo "[download] SHA256SUMS に ${f} がありません" >&2; exit 1 ;;
      *) echo "[download] ${f} は SHA256SUMS に無いので照合しません（設定ファイル）" >&2; continue ;;
    esac
  fi
  ( cd "$SNAP" && grep " ${f}\$" SHA256SUMS | sha256sum -c - )
done
