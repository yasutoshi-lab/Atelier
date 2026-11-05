#!/usr/bin/env bash
# このホスト用の起動ラッパー。user@ の外（システム側）で動かし、メモリ上限を付ける。
# systemd-oomd が user@1000 ごと GNOME を kill するのを避けるため（既定は MemoryHigh=32G / MemoryMax=40G）。
# 上限は環境変数で変えられる: MEM_HIGH・MEM_MAX・MEM_SWAP_MAX（既定 infinity。0 にするとスワップを使わず、超えたら kill される）
# QWEN_QUANT・QWEN_OFFLOAD を付けて呼ぶと、ジョブにも渡す（serve.sh・download.sh 用）
# 使い方: scripts/run_job.sh <ジョブ名> <コマンド...>
#   例: scripts/run_job.sh qwen-gen .venv/bin/python scripts/generate.py --prompt-file prompts/sample.txt
# ログ: logs/<ジョブ名>-<時刻>.log  / 状態確認: systemctl status <ジョブ名>
set -euo pipefail
cd "$(dirname "$0")/.."
NAME=$1; shift
LOG="logs/${NAME}-$(date +%Y%m%d-%H%M%S).log"
sudo systemd-run --uid="$(id -u)" --gid="$(id -g)" --unit="$NAME" \
  -p MemoryHigh="${MEM_HIGH:-32G}" -p MemoryMax="${MEM_MAX:-40G}" -p MemorySwapMax="${MEM_SWAP_MAX:-infinity}" \
  -p WorkingDirectory="$PWD" \
  -p StandardOutput="append:$PWD/$LOG" -p StandardError="append:$PWD/$LOG" \
  --setenv=HOME="$HOME" --setenv=HF_HUB_OFFLINE=1 ${QWEN_OFFLOAD:+--setenv=QWEN_OFFLOAD=$QWEN_OFFLOAD} ${QWEN_QUANT:+--setenv=QWEN_QUANT=$QWEN_QUANT} \
  "$@"
echo "unit=$NAME log=$LOG"
