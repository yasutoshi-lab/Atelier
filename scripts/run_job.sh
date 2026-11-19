#!/usr/bin/env bash
# このホスト用の起動ラッパー。user@ の外（システム側）で動かし、メモリ上限を付ける。
# systemd-oomd が user@1000 ごと GNOME を kill するのを避けるため（既定は MemoryHigh=44G / MemoryMax=48G。
# 既定の full-layer は約 30 GiB 使う。32G では te-layer の Q8_0 でもスワップに入って遅くなった）。
# 上限は環境変数で変えられる: MEM_HIGH・MEM_MAX・MEM_SWAP_MAX（既定 infinity。0 にするとスワップを使わず、超えたら kill される）
# ATELIER_MODEL_TYPE・ATELIER_H3_TEXT・PYTORCH_CUDA_ALLOC_CONF・QWEN_IGNORE_BUDGET・QWEN_MODE・QWEN_MODEL・QWEN_QUANT・QWEN_OFFLOAD・QWEN_PREFIX_KV・QWEN_SERVE_ARGS・QWEN_TE_GGUF・QWEN_TE_QUANT・QWEN_TE_TAIL_GGUF・CUDA_VISIBLE_DEVICES・HF_HUB_CACHE・HF_HOME を付けて呼ぶと、ジョブにも渡す（serve.sh・download.sh・bench 用）
# PATH も渡す（./setup.sh が uv を使うため。systemd の既定の PATH には ~/.local/bin が無い）
# 使い方: scripts/run_job.sh <ジョブ名> <コマンド...>
#   例: scripts/run_job.sh qwen-gen .venv/bin/python scripts/generate.py --prompt-file prompts/sample.txt
# ログ: logs/<ジョブ名>-<時刻>.log  / 状態確認: systemctl status <ジョブ名>
set -euo pipefail
cd "$(dirname "$0")/.."
NAME=$1; shift
LOG="logs/${NAME}-$(date +%Y%m%d-%H%M%S).log"
# OOMPolicy=continue: 上限に当たったとき、OOM killer が止めるのはいちばん大きいプロセス（vLLM）だけにし、
# ユニットごとは止めない（計測では、親の measure.py が「RAM 不足で落ちた」と記録して次の組へ進める。#95）
# 値に空白が入るもの（QWEN_SERVE_ARGS）もあるので、配列で組む
PASS=()
for k in ATELIER_MODEL_TYPE ATELIER_H3_TEXT H3_REF2 PYTORCH_CUDA_ALLOC_CONF QWEN_IGNORE_BUDGET QWEN_MODE QWEN_OFFLOAD QWEN_QUANT QWEN_PREFIX_KV QWEN_MODEL QWEN_SERVE_ARGS QWEN_TE_GGUF QWEN_TE_QUANT QWEN_TE_TAIL_GGUF CUDA_VISIBLE_DEVICES HF_HUB_CACHE HF_HOME; do
  [[ -n ${!k:-} ]] && PASS+=("--setenv=$k=${!k}")
done
sudo systemd-run --uid="$(id -u)" --gid="$(id -g)" --unit="$NAME" \
  -p MemoryHigh="${MEM_HIGH:-44G}" -p MemoryMax="${MEM_MAX:-48G}" -p MemorySwapMax="${MEM_SWAP_MAX:-infinity}" \
  -p WorkingDirectory="$PWD" \
  -p OOMPolicy=continue \
  -p StandardOutput="append:$PWD/$LOG" -p StandardError="append:$PWD/$LOG" \
  --setenv=HOME="$HOME" --setenv=PATH="$PATH" --setenv=HF_HUB_OFFLINE=1 "${PASS[@]}" \
  "$@"
echo "unit=$NAME log=$LOG"
