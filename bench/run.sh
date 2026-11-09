#!/usr/bin/env bash
# ベンチマークの入口。この端末に収まる量子化×オフロード方式をすべて測り、bench/results/<端末名>-<日付>/ に保存する。
#
# 使い方: bench/run.sh [オプション]
#   --name NAME          端末の呼び名。既定はハードウェアから作る（CPU_RAM の世代-速度-容量_GPU の型番-容量_CUDA。
#                        例: i9-14900hx_ddr5-4800-64GiB_rtx4090-laptop-16GiB_CU130）。
#                        ホスト名・IP アドレスなど、個体を特定できる名前は使わない（ホスト名と同じなら止める）
#   --conditions LIST    測る条件（既定 t2i,ref）。t2i は text-to-image、ref は参考画像 1 枚
#   --quants LIST        量子化を絞る（例: Q8_0,Q4_0）。既定は収まるものすべて
#   --offloads LIST      オフロード方式を絞る（例: full-layer）
#   --date YYYYMMDD      結果のディレクトリの日付（既定は今日）。同じ日付で流し直すと、測定済みの組み合わせは飛ばす
#   --no-download        足りない GGUF・公式の BF16 を取得しない（未取得の組み合わせは飛ばして記録する）
#   --no-bf16            完全精度（公式の Qwen/Qwen-Image-2.1-Turbo の BF16）を測らない
#   --job MODE           計測の動かし方。system は scripts/run_job.sh（sudo systemd-run）、user はユーザーの systemd の
#                        一時的なサービス（sudo 不要）、none はこのシェルで直接（メモリ上限なし）。既定は sudo が使えれば system、
#                        使えなければ user
#   --no-job             --job none と同じ
#   --port PORT          計測用サーバーのポート（既定 8091）
#
# 完全精度（BF16）は、GGUF を測り終えてから、公式の Qwen/Qwen-Image-2.1-Turbo の DiT（約 14.2 GB）で測り、画質の基準にする。
# Q8_0 で VRAM 不足（OOM）が 1 件でもあれば、BF16 は取得も計測もしない（Q8_0 より大きいので収まらない）。
#
# メモリ上限は、計測の直前に空いている RAM に合わせて決める（MemoryMax = min(48G, MemAvailable − 4G)、
# MemoryHigh = MemoryMax − 1G、スワップ 0）。環境変数 MEM_HIGH・MEM_MAX・MEM_SWAP_MAX で上書きできる。
# GGUF の取得は回線によって途中で止まるので、失敗したら DOWNLOAD_RETRIES 回（既定 5）までやり直す。
# 2 回目からは xet を使わず HTTP で取る（HF_HUB_DISABLE_XET=1）。読み取りの待ち時間は HF_HUB_DOWNLOAD_TIMEOUT（既定 120 秒）。
set -euo pipefail
cd "$(dirname "$0")/.."

NAME="" CONDITIONS="t2i,ref" QUANTS="" OFFLOADS="" DATE=$(date +%Y%m%d) DOWNLOAD=1 JOB=auto PORT=8091 BF16=1
die() { echo "エラー: $*" >&2; exit 1; }
while [[ $# -gt 0 ]]; do
  case $1 in
    --name) NAME=$2; shift 2 ;;
    --conditions) CONDITIONS=$2; shift 2 ;;
    --quants) QUANTS=$2; shift 2 ;;
    --offloads) OFFLOADS=$2; shift 2 ;;
    --date) DATE=$2; shift 2 ;;
    --no-download) DOWNLOAD=0; shift ;;
    --no-bf16) BF16=0; shift ;;
    --job) JOB=$2; shift 2 ;;
    --no-job) JOB=none; shift ;;
    --port) PORT=$2; shift 2 ;;
    -h|--help) sed -n '2,26p' "$0" | sed 's/^# \{0,1\}//'; exit 0 ;;
    *) die "未知の引数: $1（--help で使い方）" ;;
  esac
done
[[ -x .venv/bin/python ]] || die ".venv がありません。先に scripts/setup.sh を実行してください"
PY=.venv/bin/python
[[ -n $NAME ]] || NAME=$("$PY" bench/plan.py --hw-name)
[[ $NAME =~ ^[A-Za-z0-9._-]+$ ]] || die "--name には英数字と . _ - だけを使ってください"
HOST=$(hostname 2>/dev/null || true)
for h in "$HOST" "${HOST%%.*}"; do
  [[ -n $h && ${NAME,,} == "${h,,}" ]] && die "--name にホスト名（$h）は使えません。GPU の型番など、個体を特定できない名前にしてください"
done
[[ $DATE =~ ^[0-9]{8}$ ]] || die "--date は YYYYMMDD で指定してください"
if [[ $JOB == auto ]]; then
  if sudo -n true 2>/dev/null; then JOB=system; else JOB=user; fi
fi
[[ $JOB =~ ^(system|user|none)$ ]] || die "--job は system・user・none のどれかです"
echo "== 端末の呼び名: $NAME（計測の動かし方: $JOB）"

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
      for try in $(seq 1 "${DOWNLOAD_RETRIES:-5}"); do
        echo "== 取得: ${qo%%:*}（$try 回目）"
        xet=(); (( try > 1 )) && xet=(HF_HUB_DISABLE_XET=1)
        # 遅い回線では 10 秒（huggingface_hub の既定）データが届かないことがあり、読み取りのタイムアウトで失敗して、
        # 次の回は途中のファイルを使わず最初から取り直してしまう。待ち時間を長くして、1 回の取得で取り切る
        env "${xet[@]}" HF_HUB_DOWNLOAD_TIMEOUT=${HF_HUB_DOWNLOAD_TIMEOUT:-120} \
          QWEN_QUANT=${qo%%:*} QWEN_OFFLOAD=${qo##*:} scripts/download.sh && break
        (( try == ${DOWNLOAD_RETRIES:-5} )) && die "${qo%%:*} を取得できませんでした。同じ --date で流し直すと、続きから取得します"
        sleep 30
      done
    done
    plan --json > "$OUT/plan.json"
  else
    echo "未取得の GGUF（${MISSING}）は測らずに飛ばします"
  fi
fi

AVAIL_GIB=$(awk '/^MemAvailable:/{printf "%d", $2/1024/1024}' /proc/meminfo)
MAX=$(( AVAIL_GIB - 4 < 48 ? AVAIL_GIB - 4 : 48 ))
export MEM_MAX=${MEM_MAX:-${MAX}G} MEM_HIGH=${MEM_HIGH:-$(( MAX - 1 ))G} MEM_SWAP_MAX=${MEM_SWAP_MAX:-0}
UNIT=qwen-bench-$NAME

# plan.json（GGUF）や plan_bf16.json（公式の BF16）の組み合わせを測る。ログは $RAW/measure.log に足していく
measure() {
  local plan=$1 from log
  local cmd=("$PY" bench/measure.py --plan "$PWD/$plan" --raw "$PWD/$RAW" --conditions "$CONDITIONS" --port "$PORT")
  from=$(( $(wc -l < "$RAW/measure.log" 2>/dev/null || echo 0) + 1 ))
  if [[ $JOB == none ]]; then
    echo "== 計測 $plan（このシェルで直接。メモリ上限なし）"
    "${cmd[@]}" 2>&1 | tee -a "$RAW/measure.log"
  elif [[ $JOB == user ]]; then
    # sudo が使えない端末向け。ユーザーの systemd の一時的なサービスとして、同じメモリ上限を付けて動かし、終わるまで待つ。
    # スコープ（--scope）は、端末によってはいまのプロセスを移せずに失敗する（Permission denied）ので使わない。
    # サービスはこのシェルの環境変数を引き継がないので、計測に関わるものだけを渡す
    systemctl --user reset-failed "$UNIT.service" 2>/dev/null || true
    local envs=(--setenv=HF_HUB_OFFLINE=1)
    while IFS= read -r v; do envs+=(--setenv="$v"); done < <(env | grep -E '^(PATH|HOME|LANG|CUDA_[A-Z_]+|HF_[A-Z_]+|QWEN_[A-Z_]+|TRITON_[A-Z_]+)=')
    echo "== 計測 $plan（ユーザーのサービス $UNIT.service、MemoryHigh=$MEM_HIGH MemoryMax=$MEM_MAX MemorySwapMax=$MEM_SWAP_MAX）"
    trap 'echo; echo "止めるには systemctl --user stop $UNIT.service。再開は同じ --date で bench/run.sh"; exit 130' INT
    systemd-run --user --wait --pipe --quiet --unit="$UNIT" -p WorkingDirectory="$PWD" -p MemoryHigh="$MEM_HIGH" \
      -p MemoryMax="$MEM_MAX" -p MemorySwapMax="$MEM_SWAP_MAX" "${envs[@]}" "${cmd[@]}" 2>&1 | tee -a "$RAW/measure.log" || true
    trap - INT
  else
    systemctl is-active -q "$UNIT" && die "ユニット $UNIT がすでに動いています（止めるには sudo systemctl stop $UNIT）"
    sudo systemctl reset-failed "$UNIT" 2>/dev/null || true
    echo "== 計測 $plan（ユニット $UNIT、MemoryHigh=$MEM_HIGH MemoryMax=$MEM_MAX MemorySwapMax=$MEM_SWAP_MAX）"
    local start
    start=$(scripts/run_job.sh "$UNIT" "${cmd[@]}")
    echo "$start"
    log=${start##*log=}
    trap 'echo; echo "計測はユニット $UNIT で続いています。止めるには sudo systemctl stop $UNIT。再開は同じ --date で bench/run.sh"; exit 130' INT
    sleep 1
    tail -n +1 -F "$log" 2>/dev/null & local tailpid=$!
    while systemctl is-active -q "$UNIT"; do sleep 5; done
    sleep 1; kill "$tailpid" 2>/dev/null || true
    trap - INT
    cat "$log" >> "$RAW/measure.log"
  fi
  tail -n +"$from" "$RAW/measure.log" | grep -q '^MEASURE_DONE' \
    || die "計測が最後まで終わりませんでした（ログ: $RAW/measure.log）。同じ --date で流し直すと、続きから測ります"
}

measure "$OUT/plan.json"

# 完全精度（BF16）: 公式の Qwen/Qwen-Image-2.1-Turbo の DiT で測り、画質の基準にする。
# GGUF を測り終えてから決める。Q8_0 で VRAM 不足が 1 件でもあれば、取得も計測もしない（plan.py --bf16）
if [[ $BF16 == 1 && ( -z $QUANTS || ,$QUANTS, == *,BF16,* ) ]]; then
  echo "== 完全精度（公式の Turbo 版の BF16）"
  bplan() { "$PY" bench/plan.py --bf16 --raw "$RAW" ${OFFLOADS:+--offloads "$OFFLOADS"} "$@"; }
  bplan
  bplan --json > "$OUT/plan_bf16.json"
  if "$PY" -I -c 'import json,sys; p=json.load(open(sys.argv[1])); sys.exit(0 if p["runs"] and not all(r["downloaded"] for r in p["runs"]) else 1)' "$OUT/plan_bf16.json"; then
    if [[ $DOWNLOAD == 1 ]]; then
      for try in $(seq 1 "${DOWNLOAD_RETRIES:-5}"); do
        echo "== 取得: 公式の Turbo 版の DiT（BF16、約 14.2 GB）（$try 回目）"
        xet=(); (( try > 1 )) && xet=(HF_HUB_DISABLE_XET=1)
        env "${xet[@]}" "$PY" bench/fetch_bf16.py && break
        (( try == ${DOWNLOAD_RETRIES:-5} )) && die "公式の BF16 の DiT を取得できませんでした。同じ --date で流し直すと、続きから取得します"
        sleep 30
      done
      bplan --json > "$OUT/plan_bf16.json"
    else
      echo "公式の BF16 の DiT が未取得なので、測らずに飛ばします（--no-download）"
    fi
  fi
  if "$PY" -I -c 'import json,sys; p=json.load(open(sys.argv[1])); sys.exit(0 if any(r["downloaded"] for r in p["runs"]) else 1)' "$OUT/plan_bf16.json"; then
    measure "$OUT/plan_bf16.json"
  fi
fi

echo "== 集計"
"$PY" bench/score.py --out "$OUT" --raw "$RAW" --name "$NAME" --date "$DATE"
"$PY" bench/report.py
echo "完了: $OUT/summary.md（生データは $RAW）"
