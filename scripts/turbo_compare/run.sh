#!/usr/bin/env bash
# UC 版と Turbo 版の Q8_0 を、同じ条件・プロンプト・シードで順に生成する（Issue #11）。
# 使い方: scripts/run_job.sh qwen-turbo-cmp scripts/turbo_compare/run.sh [出力ディレクトリ]
set -euo pipefail
cd "$(dirname "$0")/../.."
OUT=${1:-outputs/turbo-compare}
HUB=${HF_HUB_CACHE:-$HOME/.cache/huggingface/hub}
UC=$HUB/models--abenzerps--Qwen-Image-2.1-Uncensored-Quantized/snapshots/7959e658915f52274897fb573ffeda49de8dc16b/qwen-image-2.1-UC-Q8_0.gguf
TURBO=$HUB/models--abenzerps--Qwen-Image-2.1-Turbo-Quantized/snapshots/24d33ddeffd21374e8b04a84f93eb73a645fc74e/qwen-image-2.1-turbo-Q8_0.gguf
.venv/bin/python scripts/turbo_compare/gen.py "$OUT" uc "$UC" 8:1.0 50:4.0
.venv/bin/python scripts/turbo_compare/gen.py "$OUT" turbo "$TURBO" 8:1.0 50:4.0
.venv/bin/python scripts/turbo_compare/compare.py "$OUT" "$OUT/compare"
