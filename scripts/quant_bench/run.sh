#!/usr/bin/env bash
# 量子化（Q8_0・Q6_K・Q5_K_M・Q4_K_M）× オフロード（te-layer・full-layer）で、参考画像ありの生成を順に測る。
# 使い方: MEM_HIGH=44G MEM_MAX=48G MEM_SWAP_MAX=0 scripts/run_job.sh qwen-quant-bench scripts/quant_bench/run.sh <出力> <参考画像>
set -euo pipefail
cd "$(dirname "$0")/../.."
OUT=${1:-outputs/quant-bench}
REF=${2:-$OUT/ref_cafe.png}
for q in ${QUANTS:-Q8_0 Q6_K Q5_K_M Q4_K_M}; do
  for o in ${OFFLOADS:-te-layer full-layer}; do
    [ -f "$OUT/${q}_${o}.json" ] && { echo "skip $q $o"; continue; }
    .venv/bin/python scripts/quant_bench/gen_edit.py "$OUT" "$q" "$o" "$REF" 50:4.0 50:1.0
  done
done
.venv/bin/python scripts/quant_bench/compare.py "$OUT"
