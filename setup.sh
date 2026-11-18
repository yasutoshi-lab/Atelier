#!/usr/bin/env bash
# 1 回流すだけで、.venv の構築からサーバーの起動まで進める入口。
#
#   1. .venv の構築（scripts/setup.sh。ドライバに合う vLLM・PyTorch を入れる。構築済みで依存も同じなら飛ばす）
#   2. 端末に合うモデル（DiT・TE の量子化とオフロード方式）の選択（scripts/autoconfig.py。選んだ構成を 3 秒間表示する）
#   3. 選んだモデルの取得（scripts/download.sh。取得済みなら飛ばす。取得する前に容量と空きを出して確認する）
#   4. vLLM サーバーの起動（scripts/serve.sh。既定はこの端末で動かし続け、Ctrl-C で止まる）
#
# 2 回目以降は、.venv の作り直しもダウンロードもせずにサーバーを起動する。
# Web アプリ（pnpm start:dev・start:local）はサーバーを起動しないので、別の端末で起動して、このサーバーにつなぐ。
#
# 使い方:
#   ./setup.sh                  # 全部（取得が要るときは容量を出して確認する）
#   ./setup.sh --yes            # 取得の確認を省く（端末から流さないとき・自動化するときは必須）
#   ./setup.sh --background     # サーバーを裏で起動し、受付できるまで待って終わる（ログは logs/serve-<日時>.log）
#   ./setup.sh --no-serve       # 取得まで（サーバーは起動しない）
#   ./setup.sh --no-download    # 取得しない（取得済みのモデルで起動する）
#   ./setup.sh --detect         # 端末の判別と、選ぶモデルを表示するだけ
#   ./setup.sh --mode accuracy  # 選び方。accuracy は RAM 92%・VRAM 97% まで使って画質を優先、
#                               # balance（既定）は RAM 60%・VRAM 97% に抑える（環境変数 QWEN_MODE でも指定できる）
#   ./setup.sh --port 8092      # サーバーのポート（既定 8091）
#   ./setup.sh --model-type minimax  # モデル種別（qwen: Qwen-Image-2.1（既定）、minimax: MiniMax-H3-Image（#136）、
#                               # minimax-video: MiniMax-H3（動画＋音声。#160））。環境変数 ATELIER_MODEL_TYPE でも指定できる。
#                               # minimax-video は、公式のリポジトリに同梱の VAE の Python コードを読み込んで実行する
#   ./setup.sh --gpu 1          # 使う GPU（nvidia-smi の番号。複数枚の並列化なら 0,1）。CUDA_VISIBLE_DEVICES に渡し、
#                               # 見積もり・起動・サービスが同じ GPU を指す（環境変数 ATELIER_GPU でも指定できる。#147）
#   ./setup.sh --allow-busy-gpu # 使う GPU をほかのプロセスが使っていても止まらない（既定は、PID と使っている VRAM を出して止まる。
#                               # 環境変数 ATELIER_ALLOW_BUSY_GPU=1 でも指定できる。見積もりは GPU の総容量のまま）
#   ./setup.sh --recreate       # .venv を作り直す（scripts/setup.sh に渡す。--reinstall・--variant も渡せる）
#
# モデル・量子化・オフロード方式は、環境変数 QWEN_MODEL・QWEN_QUANT・QWEN_TE_QUANT・QWEN_OFFLOAD で固定できる（scripts/serve.sh と同じ）。
# 選んだ構成（固定したものも含む）が --mode の予算に収まらないときは、エラーで止まる（#103）。
# サーバーがロード中に落ちたとき・QWEN_LOAD_TIMEOUT 秒（既定 600。minimax-video は 3600）待っても受付できないときは、1 段下の組（画質の順位で次の組の
# うち、見積もりのメモリが少ないもの）で 1 度だけ起動し直す（#104。QWEN_FALLBACK=0 で止める）。
# このホストのようにデスクトップ環境で長く動かすときは、メモリ上限を付けて起動する（doc/setup.md）:
#   scripts/run_job.sh qwen-serve ./setup.sh --yes
set -euo pipefail
cd "$(dirname "$0")"

YES=0
SERVE=1
DOWNLOAD=1
DETECT=0
BACKGROUND=0
PORT=8091
MODE=${QWEN_MODE:-balance}
MODEL_TYPE=${ATELIER_MODEL_TYPE:-qwen}
GPU=${ATELIER_GPU:-}
VENV_ARGS=()
while [[ $# -gt 0 ]]; do
  case "$1" in
    -y|--yes) YES=1; shift ;;
    --no-serve) SERVE=0; shift ;;
    --no-download) DOWNLOAD=0; shift ;;
    --detect) DETECT=1; shift ;;
    --background) BACKGROUND=1; shift ;;
    --port) PORT=$2; shift 2 ;;
    --mode) MODE=${2:-}; shift 2 ;;
    --mode=*) MODE=${1#--mode=}; shift ;;
    --model-type) MODEL_TYPE=${2:-}; shift 2 ;;
    --model-type=*) MODEL_TYPE=${1#--model-type=}; shift ;;
    --gpu) GPU=${2:-}; shift 2 ;;
    --gpu=*) GPU=${1#--gpu=}; shift ;;
    --allow-busy-gpu) export ATELIER_ALLOW_BUSY_GPU=1; shift ;;
    --recreate|--reinstall) VENV_ARGS+=("$1"); shift ;;
    --variant) VENV_ARGS+=("$1" "$2"); shift 2 ;;
    -h|--help) sed -n '2,36p' "$0"; exit 0 ;;
    *) echo "不明な引数: $1（./setup.sh --help）" >&2; exit 2 ;;
  esac
done

case "$MODE" in
  accuracy|balance) ;;
  *) echo "--mode は accuracy か balance にしてください（指定: ${MODE:-なし}）" >&2; exit 2 ;;
esac
case "$MODEL_TYPE" in
  qwen|minimax|minimax-video) ;;
  *) echo "--model-type は qwen・minimax・minimax-video のどれかにしてください（指定: ${MODEL_TYPE:-なし}）" >&2; exit 2 ;;
esac
# download.sh・serve.sh も同じモードとモデル種別で選ぶ（3 つが同じ組み合わせになるように）
export QWEN_MODE=$MODE ATELIER_MODEL_TYPE=$MODEL_TYPE
# 使う GPU。見積もり（autoconfig.py）・GPU の確認・serve.sh が同じ GPU を指すように CUDA_VISIBLE_DEVICES で渡す（#147）。
# CUDA の番号を nvidia-smi の番号にそろえる（既定の FASTEST_FIRST では、種類の違う GPU が混ざると番号がずれる）
if [[ -n $GPU ]]; then
  [[ $GPU =~ ^[0-9]+(,[0-9]+)*$ ]] || { echo "--gpu は nvidia-smi の番号（0、1 など。複数なら 0,1）で指定してください（指定: ${GPU}）" >&2; exit 2; }
  export CUDA_VISIBLE_DEVICES=$GPU CUDA_DEVICE_ORDER=PCI_BUS_ID
fi

step() { printf '\n==== %s\n' "$*"; }
die() { echo "エラー: $*" >&2; exit 1; }
gb() { awk -v b="$1" 'BEGIN { printf "%.1f GB", b / 1e9 }'; }
health() { curl -sf -o /dev/null --max-time 2 "http://127.0.0.1:${PORT}/health"; }

# ---- 1. .venv -------------------------------------------------------------
step "1/4 .venv の構築（scripts/setup.sh）"
if [[ $DETECT -eq 1 ]]; then
  scripts/setup.sh --detect "${VENV_ARGS[@]}"
  if [[ ! -x .venv/bin/python ]]; then
    echo "（.venv がまだ無いので、モデルの選択は表示できません。./setup.sh で構築してください）"
    exit 0
  fi
else
  scripts/setup.sh "${VENV_ARGS[@]}"
fi

# ---- 2. モデルの選択 --------------------------------------------------------
step "2/4 モデルの選択（scripts/autoconfig.py、--model-type ${MODEL_TYPE}・--mode ${MODE}、GPU ${CUDA_VISIBLE_DEVICES:-既定（0 番）}）"
# 予算に収まる組み合わせが無ければ、autoconfig.py が理由を出して止まる
.venv/bin/python scripts/autoconfig.py || exit 1
[[ $DETECT -eq 1 ]] && exit 0
# 使う GPU をほかのプロセスが使っていれば、取得の前に止まる（#147）。見積もりは GPU の総容量で選ぶので、
# 空きが足りずにロード中に落ちるため。ポートでこのリポジトリのサーバーが受付中なら、4 で「起動しない」と案内するので確かめない。
# 確かめたことを serve.sh に伝え、fallback（#104）で止めたばかりのサーバーの残りを、ほかのプロセスと見誤らないようにする
if [[ $SERVE -eq 1 ]] && ! health; then
  .venv/bin/python scripts/autoconfig.py --check-gpu || exit 1
  export ATELIER_GPU_CHECKED=1
fi
eval "$(.venv/bin/python scripts/autoconfig.py --env)"
echo
echo "選んだ構成: ${PICK_LABEL}（--mode ${RUN_MODE}、見積もり VRAM ${EST_VRAM_GIB} GiB・RAM ${EST_RAM_GIB} GiB）"
if [[ ${OUTPUT:-image} == video ]]; then
  # MiniMax-H3（動画）は、動画・音声の VAE を公式のリポジトリに同梱の Python コードで読む（vLLM の --trust-remote-code）。
  # #158 で中身を確かめた（通信・外部コマンド・pickle の読み込みは無い）リビジョンに固定している
  echo "注意: ${MODEL_LABEL}は、${BASE_REPO}（リビジョン ${BASE_REVISION:0:7}）に同梱の VAE の Python コードを読み込んで実行します"
  echo "      ロードに時間がかかります（GGUF を HDD に置くと 10 分ほど）"
fi
echo "3 秒後に次へ進みます（やめるときは Ctrl-C）"
sleep 3

# ---- 3. 取得 ----------------------------------------------------------------
# いまの環境変数（QWEN_QUANT など）で選ぶ組の取得。取得済みなら何もしない。fallback（#104）でも使う
fetch_models() {
  # 取得の段だけは Hub につなぐ（scripts/run_job.sh はジョブに HF_HUB_OFFLINE=1 を付けるので外す。起動の段はオフラインのまま）
  local PLAN NEED ans
  PLAN=$(env -u HF_HUB_OFFLINE .venv/bin/python scripts/autoconfig.py --plan) || exit 1
  eval "$PLAN"
  NEED=$((PLAN_GGUF_BYTES + PLAN_BASE_BYTES))
  if [[ $PLAN_GGUF_NEEDED -eq 0 && $PLAN_BASE_NEEDED -eq 0 ]]; then
    echo "取得済み（${PLAN_GGUF_FILE}${PLAN_TE_GGUF_FILE:+・${PLAN_TE_GGUF_FILE}}${PLAN_TE_TAIL_FILE:+・${PLAN_TE_TAIL_FILE}}・VAE などと、ベースモデルの設定類）なので、取得しない"
    return 0
  fi
  echo "取得するもの（保存先 ${PLAN_CACHE_DIR}）:"
  [[ $PLAN_GGUF_NEEDED -eq 1 ]] && echo "  - GGUF ${PLAN_GGUF_FILE}${PLAN_TE_GGUF_FILE:+・${PLAN_TE_GGUF_FILE}}${PLAN_TE_TAIL_FILE:+・${PLAN_TE_TAIL_FILE}}（UC 版以外は TE のビジョン部・VAE も。取得済みでないもの）: $(gb "$PLAN_GGUF_BYTES")"
  [[ $PLAN_BASE_NEEDED -eq 1 ]] && echo "  - ベースモデル ${BASE_REPO}（UC 版以外は設定類だけ。UC 版は text encoder・VAE も）: $(gb "$PLAN_BASE_BYTES")"
  echo "  合計 $(gb "$NEED")（空き $(gb "$PLAN_FREE_BYTES")）。回線が 100 Mbps なら約 $((NEED * 8 / 100000000 / 60 + 1)) 分"
  # 取得途中の一時ファイルの分も見込み、1 GB の余裕を残す
  [[ $NEED -lt $((PLAN_FREE_BYTES - 1000000000)) ]] || die "ディスクの空きが足りません（要 $(gb "$NEED")＋余裕、空き $(gb "$PLAN_FREE_BYTES")）"
  if [[ $YES -eq 0 ]]; then
    [[ -t 0 ]] || die "取得には確認が要ります。端末から流すか、--yes を付けてください"
    read -r -p "取得しますか？ [Y/n] " ans
    [[ -z $ans || $ans =~ ^[Yy] ]] || { echo "取得をやめました（サーバーも起動しません）"; exit 1; }
  fi
  env -u HF_HUB_OFFLINE scripts/download.sh || exit 1
}

step "3/4 モデルの取得（scripts/download.sh）"
if [[ $DOWNLOAD -eq 0 ]]; then
  echo "--no-download のため取得しない"
else
  fetch_models
fi

# ---- 4. サーバーの起動 --------------------------------------------------------
step "4/4 サーバーの起動（scripts/serve.sh、ポート ${PORT}）"
if [[ $SERVE -eq 0 ]]; then
  echo "--no-serve のため起動しない。起動するときは scripts/serve.sh ${PORT}"
  exit 0
fi
if [[ -n ${SERVE_NOTE:-} ]]; then
  echo "起動しない: ${SERVE_NOTE}"
  exit 0
fi
if health; then
  echo "ポート ${PORT} ではサーバーがすでに動いているので、起動しない（止めてから流し直すと、選び直した構成で起動する）"
  exit 0
fi
# serve.sh が取得済みの GGUF から選ぶ構成（ふつうは 2 の構成と同じ）。選べなければ理由を出して止まる
SERVE_CFG=$(.venv/bin/python scripts/autoconfig.py --env --local) || exit 1
eval "$SERVE_CFG"

# ロードに失敗したら、1 段下の組で 1 度だけ起動し直す（#104）。
# 失敗は「受付できるようになる前にサーバーが終了した」か「QWEN_LOAD_TIMEOUT 秒（既定 600）待っても受付できない」
# （メモリの上限に張り付いて足踏みしている場合など。#131）。1 段下の組は、画質の順位で次の組のうち、見積もりの RAM・VRAM が
# 少ないもの（scripts/autoconfig.py の fallback）。利用者が QWEN_QUANT などで固定したものは、固定したまま選ぶ。
# QWEN_FALLBACK=0 なら fallback せずに止まる（#103 の動作）
USER_QUANT=${QWEN_QUANT:-} USER_TE_QUANT=${QWEN_TE_QUANT:-} USER_OFFLOAD=${QWEN_OFFLOAD:-}
# 動画のモデル（MiniMax-H3）はロードが長い（#158 で 400〜640 秒）ので、既定を 3600 秒にする
if [[ ${OUTPUT:-image} == video ]]; then
  LOAD_TIMEOUT=${QWEN_LOAD_TIMEOUT:-3600}
else
  LOAD_TIMEOUT=${QWEN_LOAD_TIMEOUT:-600}
fi
FALLBACK=${QWEN_FALLBACK:-1}
SERVER_PID=""
FAIL_REASON=""

stop_server() {
  [[ -n $SERVER_PID ]] || return 0
  kill -TERM -- "-$SERVER_PID" 2>/dev/null || true
  for _ in $(seq 1 30); do
    kill -0 -- "-$SERVER_PID" 2>/dev/null || break
    sleep 1
  done
  kill -KILL -- "-$SERVER_PID" 2>/dev/null || true
  SERVER_PID=""
}

# いまの構成（QUANT・PICK_TE_QUANT・OFFLOAD）で起動し、受付できるまで待つ。
# 受付できたら 0。終了・時間切れなら、サーバーを止めて FAIL_REASON に理由を入れ、1 を返す
start_and_wait() {
  local log=$1 waited=0
  echo "起動する構成: ${PICK_LABEL}（--mode ${RUN_MODE}、見積もり VRAM ${EST_VRAM_GIB} GiB・RAM ${EST_RAM_GIB} GiB）"
  [[ ${PICK_LOW:-0} -eq 1 && -z $USER_QUANT ]] && echo "  ほかに予算に収まる組が無いので、自動では選ばない IQ3・IQ2 系の組です（#131）"
  # serve.sh にも同じ組を選ばせる（fallback の組も、この指定で起動する）
  export QWEN_QUANT=$QUANT QWEN_TE_QUANT=$PICK_TE_QUANT QWEN_OFFLOAD=$OFFLOAD
  # 別のセッション（プロセスグループ）で起動し、失敗したときに子プロセスごと止められるようにする
  if [[ -n $log ]]; then
    setsid scripts/serve.sh "$PORT" >"$log" 2>&1 < /dev/null &
  else
    setsid scripts/serve.sh "$PORT" < /dev/null &
  fi
  SERVER_PID=$!
  while (( waited < LOAD_TIMEOUT )); do
    health && return 0
    if ! kill -0 "$SERVER_PID" 2>/dev/null; then
      local rc=0
      wait "$SERVER_PID" 2>/dev/null || rc=$?
      FAIL_REASON="ロード中にサーバーが終了しました（終了コード ${rc}）"
      [[ -n $log ]] && tail -n 20 "$log" >&2
      SERVER_PID=""
      return 1
    fi
    sleep 5
    waited=$((waited + 5))
  done
  FAIL_REASON="${LOAD_TIMEOUT} 秒待っても受付できるようになりませんでした（メモリが足りずに足踏みしている可能性があります）"
  [[ -n $log ]] && tail -n 20 "$log" >&2
  stop_server
  return 1
}

load_failed() {
  die "${FAIL_REASON}${1:+（$1）}。構成: ${PICK_LABEL}、--mode ${RUN_MODE}、見積もり VRAM ${EST_VRAM_GIB} GiB・RAM ${EST_RAM_GIB} GiB、予算 ${BUDGET}。
  見積もりより多くメモリを使った可能性があります。QWEN_QUANT（DiT）・QWEN_TE_QUANT（TE）で小さい量子化を指定して流し直してください"
}

# 1 段下の組を選び、要れば取得する。選べなければ 1 を返す
pick_fallback() {
  local cfg
  cfg=$(QWEN_QUANT=$USER_QUANT QWEN_TE_QUANT=$USER_TE_QUANT QWEN_OFFLOAD=$USER_OFFLOAD \
        .venv/bin/python scripts/autoconfig.py --env --after "${QUANT}:${PICK_TE_QUANT}:${OFFLOAD}") || return 1
  local failed_label=$PICK_LABEL
  eval "$cfg"
  echo
  echo "== ${failed_label} を起動できなかったので、1 段下の ${PICK_LABEL} で起動し直します（#104。QWEN_FALLBACK=0 で止められる）"
  if [[ -z $GGUF_PATH || ( -n $TE_GGUF_FILE && -z $TE_GGUF_PATH ) ]]; then
    [[ $DOWNLOAD -eq 1 ]] || { echo "  ${PICK_LABEL} の GGUF が未取得で、--no-download なので起動し直しません" >&2; return 1; }
    QWEN_QUANT=$QUANT QWEN_TE_QUANT=$PICK_TE_QUANT QWEN_OFFLOAD=$OFFLOAD fetch_models
  fi
}

LOG=""
if [[ $BACKGROUND -eq 1 ]]; then
  mkdir -p logs
  LOG="logs/serve-$(date +%Y%m%d-%H%M%S).log"
  echo "裏で起動する（ログ ${LOG}）。受付できるまで最大 ${LOAD_TIMEOUT} 秒待つ…"
else
  echo "この端末で動かし続ける（Ctrl-C で止まる）。読み込みに 1 分ほどかかる。受付できるようになったら、別の端末で:"
  echo "  pnpm start:local                        # Web アプリ（http://localhost:3000。README のクイックスタート）"
  echo "  .venv/bin/python scripts/cli.py \"A ceramic teapot on a wooden table\""
  # サーバーは別のプロセスグループなので、Ctrl-C・停止のときはこちらで止める
  trap 'echo; echo "サーバーを止めます…"; stop_server; exit 130' INT TERM
fi

if ! start_and_wait "$LOG"; then
  if [[ $FALLBACK -ne 1 ]]; then
    load_failed "QWEN_FALLBACK=0 なので、1 段下の組には切り替えません"
  fi
  echo "${FAIL_REASON}" >&2
  pick_fallback || load_failed "1 段下の組がありません"
  if [[ $BACKGROUND -eq 1 ]]; then
    LOG="logs/serve-$(date +%Y%m%d-%H%M%S).log"
    echo "裏で起動する（ログ ${LOG}）"
  fi
  start_and_wait "$LOG" || load_failed "1 段下の組でも起動できませんでした"
fi

echo "受付できるようになった: http://127.0.0.1:${PORT}（${PICK_LABEL}）"
if [[ $BACKGROUND -eq 1 ]]; then
  echo "止めるとき: kill -- -${SERVER_PID}"
  echo "Web アプリ: pnpm start:local（http://localhost:3000。README のクイックスタート）"
  exit 0
fi
wait "$SERVER_PID"
