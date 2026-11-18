#!/usr/bin/env bash
# ベンチマークの入口（#106）。setup.sh の --mode（accuracy・balance）の予算で DiT × TE の組み合わせを決めて測り、
# bench/results/<端末名>-<日付>/ に保存する。測る組み合わせ（bench/plan.py）:
#   ① モードごとに、setup.sh が選ぶ組（基準の組）の TE に固定して、予算に収まる DiT をすべて
#   ② モードごとに、基準の組の DiT に固定して、予算に収まる TE をすべて
#   ③ DiT と TE が同じ量子化の組で、accuracy の予算に収まるものすべて（モードによらず 1 回）
# 同じ組が重なれば 1 回だけ測る。オフロード方式は組ごとに、予算に収まるうち最も速いもの。
#
# 使い方: bench/run.sh [オプション]
#   --name NAME          端末の呼び名。既定はハードウェアから作る（CPU_RAM の世代-速度-容量_GPU の型番-容量_CUDA。
#                        例: i9-14900hx_ddr5-4800-64GiB_rtx4090-laptop-16GiB_CU130）。
#                        ホスト名・IP アドレスなど、個体を特定できる名前は使わない（ホスト名と同じなら止める）
#   --conditions LIST    測る条件（既定 t2i,ref）。t2i は text-to-image、ref は参考画像 1 枚
#   --modes LIST         ①②を測るモード（既定 accuracy,balance）
#   --no-same            ③（同じ量子化の組）を測らない
#   --try LIST           予算によらず測る組（DIT:TE のカンマ区切り。例: IQ2_XS:IQ2_XS,IQ2_S:IQ2_S）。集合「試し」になる。
#                        予算に収まる組が無い端末で、小さい組が動くかを確かめるためのもの（#128）
#   --date YYYYMMDD      結果のディレクトリの日付（既定は今日）。同じ日付で流し直すと、測定済みの組み合わせは飛ばす
#   --skip-missing       GGUF が無い組を飛ばして測る（既定は、足りないファイルを出して止まる）
#   --job MODE           計測の動かし方。system は scripts/run_job.sh（sudo systemd-run）、user はユーザーの systemd の
#                        一時的なサービス（sudo 不要）、none はこのシェルで直接（メモリ上限なし）。既定は sudo が使えれば system、
#                        使えなければ user
#   --no-job             --job none と同じ
#   --port PORT          計測用サーバーのポート（既定 8091）
#   --model-type TYPE    モデル種別（qwen / minimax。既定は環境変数 ATELIER_MODEL_TYPE、無ければ qwen。その既定の版を測る。#136）
#   --h3-text            MiniMax-H3-Image で、すべての組に TE の残層（text_encoder_tail/）を足して測り、説明文・翻訳の速さも測る（#153）。
#                        端末の呼び名の末尾に -tail を付け、残層なしの記録と分ける。付けなければ残層を読まない（#95 と同じ条件）
#
# モデルは取得しない。公開している GGUF とベースモデルを先に用意しておく（bench/models.sh。HDD からのコピーなど）。
# メモリ上限は、計測の直前に空いている RAM に合わせて決める（MemoryMax = min(48G, MemAvailable − 4G)、
# MemoryHigh = MemoryMax − 1G、スワップ 0）。環境変数 MEM_HIGH・MEM_MAX・MEM_SWAP_MAX で上書きできる。
# 予算の基準はこの上限（MemoryHigh・MemoryMax の小さいほう）で、setup.sh を scripts/run_job.sh から起動したときと同じ。
set -euo pipefail
cd "$(dirname "$0")/.."

NAME="" CONDITIONS="t2i,ref" MODES="accuracy,balance" SAME=1 TRY="" DATE=$(date +%Y%m%d) SKIP_MISSING=0 JOB=auto PORT=8091
die() { echo "エラー: $*" >&2; exit 1; }
while [[ $# -gt 0 ]]; do
  case $1 in
    --name) NAME=$2; shift 2 ;;
    --conditions) CONDITIONS=$2; shift 2 ;;
    --modes) MODES=$2; shift 2 ;;
    --no-same) SAME=0; shift ;;
    --try) TRY=$2; shift 2 ;;
    --date) DATE=$2; shift 2 ;;
    --skip-missing) SKIP_MISSING=1; shift ;;
    --job) JOB=$2; shift 2 ;;
    --no-job) JOB=none; shift ;;
    --port) PORT=$2; shift 2 ;;
    --model-type) export ATELIER_MODEL_TYPE=$2; shift 2 ;;
    --h3-text) export BENCH_H3_TEXT=1; shift ;;
    -h|--help) sed -n '2,32p' "$0" | sed 's/^# \{0,1\}//'; exit 0 ;;
    *) die "未知の引数: $1（--help で使い方）" ;;
  esac
done
[[ -x .venv/bin/python ]] || die ".venv がありません。先に scripts/setup.sh を実行してください"
PY=.venv/bin/python
[[ -n $NAME ]] || NAME=$("$PY" bench/plan.py --hw-name)
# 残層を足した記録は、呼び名で残層なしの記録と分ける（#153）
[[ ${BENCH_H3_TEXT:-0} == 1 && $NAME != *-tail ]] && NAME=$NAME-tail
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

AVAIL_GIB=$(awk '/^MemAvailable:/{printf "%d", $2/1024/1024}' /proc/meminfo)
MAX=$(( AVAIL_GIB - 4 < 48 ? AVAIL_GIB - 4 : 48 ))
export MEM_MAX=${MEM_MAX:-${MAX}G} MEM_HIGH=${MEM_HIGH:-$(( MAX - 1 ))G} MEM_SWAP_MAX=${MEM_SWAP_MAX:-0}
UNIT=qwen-bench-$NAME
# 予算の基準は、計測のジョブに付けるメモリ上限（--no-job なら端末の総容量）
LIMIT_ARGS=()
[[ $JOB != none ]] && LIMIT_ARGS=(--mem-high "$MEM_HIGH" --mem-max "$MEM_MAX")
plan() {
  local same=() try=(); [[ $SAME == 0 ]] && same=(--no-same); [[ -n $TRY ]] && try=(--try "$TRY")
  "$PY" bench/plan.py --modes "$MODES" "${same[@]}" "${try[@]}" "${LIMIT_ARGS[@]}" "$@"
}

echo "== 環境情報 → $OUT/env.json"
bench/collect_env.sh > "$OUT/env.json"

echo "== 測る組み合わせ"
plan
plan --json > "$OUT/plan.json"

MISSING=$("$PY" -I -c 'import json,sys; p=json.load(open(sys.argv[1]))
files = sorted({f for r in p["runs"] for f in r["missing"]})
if not p["base_downloaded"]: files.append("ベースモデル（Qwen/Qwen-Image-2.1）")
print("\n".join(files))' "$OUT/plan.json")
if [[ -n $MISSING ]]; then
  echo "足りないモデル:"
  sed 's/^/  - /' <<< "$MISSING"
  if [[ $SKIP_MISSING == 1 ]]; then
    echo "これらを使う組は測らずに飛ばします（--skip-missing）"
  else
    die "モデルが足りません。bench/models.sh copy <HDD の hub> でコピーするか、bench/models.sh fetch で取得してから流し直してください（足りない組を飛ばすなら --skip-missing）"
  fi
fi

# plan.json の組み合わせを測る。ログは $RAW/measure.log に足していく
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
    while IFS= read -r v; do envs+=(--setenv="$v"); done < <(env | grep -E '^(PATH|HOME|LANG|ATELIER_MODEL_TYPE|ATELIER_H3_TEXT|BENCH_H3_TEXT|H3_REF2|CUDA_[A-Z_]+|HF_[A-Z_]+|QWEN_[A-Z_]+|TRITON_[A-Z_]+)=')
    echo "== 計測 $plan（ユーザーのサービス $UNIT.service、MemoryHigh=$MEM_HIGH MemoryMax=$MEM_MAX MemorySwapMax=$MEM_SWAP_MAX）"
    trap 'echo; echo "止めるには systemctl --user stop $UNIT.service。再開は同じ --date で bench/run.sh"; exit 130' INT
    systemd-run --user --wait --pipe --quiet --unit="$UNIT" -p WorkingDirectory="$PWD" -p MemoryHigh="$MEM_HIGH" \
      -p MemoryMax="$MEM_MAX" -p MemorySwapMax="$MEM_SWAP_MAX" -p OOMPolicy=continue "${envs[@]}" "${cmd[@]}" 2>&1 | tee -a "$RAW/measure.log" || true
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

echo "== 集計"
"$PY" bench/score.py --out "$OUT" --raw "$RAW" --name "$NAME" --date "$DATE"
"$PY" bench/report.py
echo "完了: $OUT/summary.md（生データは $RAW）"
