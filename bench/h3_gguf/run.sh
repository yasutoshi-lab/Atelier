#!/bin/bash
# MiniMax-H3-Image を DiT・TE の GGUF から読んで起動し、BF16 の基準（#90）と同じ条件で画像を作って止める（#91）。
#
# 使い方: bench/h3_gguf/run.sh <DiT の GGUF> <TE の GGUF> <出力先> [<オフロードの設定（JSON）>]
#
# - ベースモデル（MiniMaxAI/MiniMax-H3-Image）のスナップショットは HF キャッシュから探す（tokenizer・processor・VAE・PDD のヘッド）
# - TE の GGUF と同じディレクトリに mmproj-F16.gguf を置く（ビジョン部）
# - DiT・TE に - を渡すと、ベースモデルの BF16（safetensors）を読む（片方だけ GGUF にして切り分ける用）
# - オフロードの既定は、基準と同じ「DiT は常駐、TE だけ層単位で流す」
# - GPU は CUDA_VISIBLE_DEVICES で選ぶ。ポートは PORT（既定 8095）。h3_ref.py に足す引数は H3_REF_ARGS（空白区切り）
set -euo pipefail
cd "$(dirname "$0")/../.."
DIT=${1:?DiT の GGUF}
TE=${2:?TE の GGUF}
OUT=${3:?出力先}
OFFLOAD=${4:-'{"mode":"layer","components":["text_encoder"]}'}
PORT=${PORT:-8095}
SNAP=$(ls -d "${HF_HUB_CACHE:-$HOME/.cache/huggingface/hub}"/models--MiniMaxAI--MiniMax-H3-Image/snapshots/*/ | head -1)
mkdir -p "$OUT"
LOG=$OUT/serve.log
QUANT=()
[[ $DIT == - ]] || QUANT=(--diffusion-quantization-config "{\"method\":\"gguf\",\"gguf_model\":\"$DIT\"}")
[[ $TE == - ]] && TE=""
QWEN_TE_GGUF=$TE HF_HUB_OFFLINE=1 setsid .venv/bin/vllm serve "$SNAP" --omni --num-gpus 1 \
  --served-model-name MiniMaxAI/MiniMax-H3-Image "${QUANT[@]}" \
  --diffusion-offload-config "$OFFLOAD" \
  --host 127.0.0.1 --port "$PORT" > "$LOG" 2>&1 < /dev/null &
PID=$!
trap 'kill -TERM -- -$PID 2>/dev/null; sleep 20; kill -KILL -- -$PID 2>/dev/null || true' EXIT
T0=$SECONDS
until curl -sf -o /dev/null "http://127.0.0.1:$PORT/health"; do
  kill -0 $PID 2>/dev/null || { echo "サーバーが終了した（$LOG）"; tail -30 "$LOG"; exit 1; }
  (( SECONDS - T0 > 1800 )) && { echo "起動待ちが 30 分を超えた"; exit 1; }
  sleep 10
done
echo "READY after $((SECONDS - T0))s"
read -r -a REF_ARGS <<<"${H3_REF_ARGS:-}"
.venv/bin/python bench/upgrade_compare/h3_ref.py --url "http://127.0.0.1:$PORT" --out "$OUT" "${REF_ARGS[@]}"
