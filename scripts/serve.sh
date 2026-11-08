#!/usr/bin/env bash
# OpenAI 互換サーバー（/v1/images/generations）を起動する。
# モデル（DiT の GGUF）は既定で Turbo 版。UC 版にするときは環境変数 QWEN_MODEL=uc を設定する。
# 量子化とオフロード方式は scripts/autoconfig.py が端末の VRAM・RAM から選ぶ。
# 固定したいときは環境変数 QWEN_QUANT（Q8_0 / Q6_K / Q5_K_M / Q4_K_M / Q4_0。UC 版は BF16 も）と
# QWEN_OFFLOAD（none / te-layer / full-layer）を設定する。
# 量子化は取得済み（HF キャッシュにある）ものから選び、GGUF はキャッシュ内のパスで渡す。
# repo/file.gguf の形で渡すと起動のたびに Hub へ問い合わせ、配布元の改名・差し替え（#5）で失敗するうえ、
# キャッシュの refs/main が書き換わる（#6）。別の GGUF を使うときは環境変数 GGUF にパスを指定する。
# 使い方: scripts/serve.sh [PORT]   既定 8091
set -euo pipefail
cd "$(dirname "$0")/.."
PORT=${1:-8091}

CFG=$(.venv/bin/python scripts/autoconfig.py --env --local)   # 検出・選択・GGUF の確認に失敗したらここで止まる
eval "$CFG"
GGUF=${GGUF:-$GGUF_PATH}
echo "[serve] model=${MODEL} quant=${QUANT} offload=${OFFLOAD} gguf=${GGUF}" >&2

# リポジトリ名を渡すと BF16 の DiT（約 14GB）まで取りにいくので、キャッシュ内のパスを渡す
BASE=$(.venv/bin/python -c 'from huggingface_hub import snapshot_download as s; print(s("Qwen/Qwen-Image-2.1", ignore_patterns=["transformer/*.safetensors","assets/*"], local_files_only=True))')

ARGS=(--host 127.0.0.1 --port "$PORT"
  --diffusion-quantization-config "{\"method\":\"gguf\",\"gguf_model\":\"${GGUF}\"}"
  --vae-use-tiling --max-num-seqs 1)
[[ -n "$OFFLOAD_CONFIG" ]] && ARGS+=(--diffusion-offload-config "$OFFLOAD_CONFIG")
# text と参考画像の K/V（プレフィックスの KV キャッシュ。全層ぶんを VRAM に置く）の持ち方。
# auto=BF16、fp8_v=V だけ FP8、fp8=K と V を FP8。VRAM 16 GB・full-layer で収まる参考画像は auto 1 枚、fp8_v 2 枚、fp8 3 枚（2026-11-06）。
# 既定は fp8_v（BF16 との差は PSNR 43 dB 前後で、見た目は変わらない）
PREFIX_KV=${QWEN_PREFIX_KV:-fp8_v}
[[ "$PREFIX_KV" != auto ]] && ARGS+=(--stage-overrides "{\"0\":{\"extras\":{\"prefix_kv_cache_dtype\":\"${PREFIX_KV}\"}}}")
echo "[serve] prefix_kv=${PREFIX_KV}" >&2
exec .venv/bin/vllm serve "$BASE" --omni --served-model-name Qwen/Qwen-Image-2.1 "${ARGS[@]}"
