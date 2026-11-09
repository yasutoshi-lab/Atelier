#!/usr/bin/env bash
# ベンチマークの入口。この端末に収まる量子化×オフロード方式をすべて測り、bench/results/<端末名>-<日付>/ に保存する。
#
# 使い方: bench/run.sh --name <端末名> [オプション]
#   --name NAME          端末の呼び名（例: sub-pc、devpc）。ホスト名は使わない（個体を特定できる情報を残さないため）
#   --conditions LIST    測る条件（既定 t2i,ref）。t2i は text-to-image、ref は参考画像 1 枚
#   --quants LIST        量子化を絞る（例: Q8_0,Q4_0）。既定は収まるものすべて
#   --offloads LIST      オフロード方式を絞る（例: full-layer）
#   --date YYYYMMDD      結果のディレクトリの日付（既定は今日）。同じ日付で流し直すと、測定済みの組み合わせは飛ばす
#   --no-download        足りない GGUF を取得しない（未取得の組み合わせは飛ばして記録する）
#   --no-job             scripts/run_job.sh（sudo systemd-run・メモリ上限付き）を使わず、このシェルで直接測る
#   --port PORT          計測用サーバーのポート（既定 8091）
#
# メモリ上限は RAM に合わせて決める（MemoryMax = min(48G, RAM − 4G)、MemoryHigh = MemoryMax − 4G、スワップ 0）。
# 環境変数 MEM_HIGH・MEM_MAX・MEM_SWAP_MAX で上書きできる。
set -euo pipefail
cd "$(dirname "$0")/.."

NAME="" CONDITIONS="t2i,ref" QUANTS="" OFFLOADS="" DATE=$(date +%Y%m%d) DOWNLOAD=1 JOB=1 PORT=8091
die() { echo "エラー: $*" >&2; exit 1; }
while [[ $# -gt 0 ]]; do
  case $1 in
    --name) NAME=$2; shift 2 ;;
    --conditions) CONDITIONS=$2; shift 2 ;;
    --quants) QUANTS=$2; shift 2 ;;
    --offloads) OFFLOADS=$2; shift 2 ;;
    --date) DATE=$2; shift 2 ;;
    --no-download) DOWNLOAD=0; shift ;;
    --no-job) JOB=0; shift ;;
    --port) PORT=$2; shift 2 ;;
    -h|--help) sed -n '2,17p' "$0" | sed 's/^# \{0,1\}//'; exit 0 ;;
    *) die "未知の引数: $1（--help で使い方）" ;;
  esac
done
[[ -n $NAME ]] || die "--name で端末の呼び名を指定してください（例: --name sub-pc）"
[[ $NAME =~ ^[A-Za-z0-9._-]+$ ]] || die "--name には英数字と . _ - だけを使ってください"
[[ $DATE =~ ^[0-9]{8}$ ]] || die "--date は YYYYMMDD で指定してください"
[[ -x .venv/bin/python ]] || die ".venv がありません。先に scripts/setup.sh を実行してください"
PY=.venv/bin/python

OUT=bench/results/$NAME-$DATE
RAW=outputs/bench/$NAME-$DATE
mkdir -p "$OUT" "$RAW"
plan() { "$PY" bench/plan.py ${QUANTS:+--quants "$QUANTS"} ${OFFLOADS:+--offloads "$OFFLOADS"} "$@"; }

echo "== 環境情報 → $OUT/env.json"
bench/collect_env.sh > "$OUT/env.json"

echo "== 測る組み合わせ"
plan
plan --json > "$OUT/plan.json"

MISSING=$("$PY" -I -c 'import json,sys; p=json.load(open(sys.argv[1])); seen=[]
for r in p["runs"]:
    if not r["downloaded"] and r["quant"] not in [s[0] for s in seen]: seen.append((r["quant"], r["offload"]))
print(" ".join(f"{q}:{o}" for q, o in seen))' "$OUT/plan.json")
if [[ -n $MISSING ]]; then
  if [[ $DOWNLOAD == 1 ]]; then
    for qo in $MISSING; do
      echo "== 取得: ${qo%%:*}"
      QWEN_QUANT=${qo%%:*} QWEN_OFFLOAD=${qo##*:} scripts/download.sh
    done
    plan --json > "$OUT/plan.json"
  else
    echo "未取得の GGUF（${MISSING}）は測らずに飛ばします"
  fi
fi

MEASURE=("$PY" bench/measure.py --plan "$PWD/$OUT/plan.json" --raw "$PWD/$RAW" --conditions "$CONDITIONS" --port "$PORT")
if [[ $JOB == 0 ]]; then
  echo "== 計測（このシェルで直接）"
  "${MEASURE[@]}" 2>&1 | tee -a "$RAW/measure.log"
else
  RAM_GIB=$(awk '/^MemTotal:/{printf "%d", $2/1024/1024}' /proc/meminfo)
  MAX=$(( RAM_GIB - 4 < 48 ? RAM_GIB - 4 : 48 ))
  export MEM_MAX=${MEM_MAX:-${MAX}G} MEM_HIGH=${MEM_HIGH:-$(( MAX - 4 ))G} MEM_SWAP_MAX=${MEM_SWAP_MAX:-0}
  UNIT=qwen-bench-$NAME
  systemctl is-active -q "$UNIT" && die "ユニット $UNIT がすでに動いています（止めるには sudo systemctl stop $UNIT）"
  sudo systemctl reset-failed "$UNIT" 2>/dev/null || true
  echo "== 計測（ユニット $UNIT、MemoryHigh=$MEM_HIGH MemoryMax=$MEM_MAX MemorySwapMax=$MEM_SWAP_MAX）"
  START=$(scripts/run_job.sh "$UNIT" "${MEASURE[@]}")
  echo "$START"
  LOG=${START##*log=}
  trap 'echo; echo "計測はユニット $UNIT で続いています。止めるには sudo systemctl stop $UNIT。再開は同じ --date で bench/run.sh"; exit 130' INT
  sleep 1
  tail -n +1 -F "$LOG" 2>/dev/null & TAIL=$!
  while systemctl is-active -q "$UNIT"; do sleep 5; done
  sleep 1; kill "$TAIL" 2>/dev/null || true
  trap - INT
  cp "$LOG" "$RAW/measure.log"
  grep -q '^MEASURE_DONE' "$LOG" || die "計測が最後まで終わりませんでした（ログ: $LOG）。同じ --date で流し直すと、続きから測ります"
fi

echo "== 集計"
"$PY" bench/score.py --out "$OUT" --raw "$RAW" --name "$NAME" --date "$DATE"
"$PY" bench/report.py
echo "完了: $OUT/summary.md（生データは $RAW）"
