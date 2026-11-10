#!/usr/bin/env bash
# 1 回流すだけで、.venv の構築からサーバーの起動まで進める入口。
#
#   1. .venv の構築（scripts/setup.sh。ドライバに合う vLLM・PyTorch を入れる。構築済みで依存も同じなら飛ばす）
#   2. 端末に合うモデル（量子化・オフロード方式）の選択（scripts/autoconfig.py。結果を表示する）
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
#   ./setup.sh --port 8092      # サーバーのポート（既定 8091）
#   ./setup.sh --recreate       # .venv を作り直す（scripts/setup.sh に渡す。--variant cu129 なども渡せる）
#
# モデル・量子化・オフロード方式は、環境変数 QWEN_MODEL・QWEN_QUANT・QWEN_OFFLOAD で固定できる（scripts/serve.sh と同じ）。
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
VENV_ARGS=()
while [[ $# -gt 0 ]]; do
  case "$1" in
    -y|--yes) YES=1; shift ;;
    --no-serve) SERVE=0; shift ;;
    --no-download) DOWNLOAD=0; shift ;;
    --detect) DETECT=1; shift ;;
    --background) BACKGROUND=1; shift ;;
    --port) PORT=$2; shift 2 ;;
    --recreate|--reinstall) VENV_ARGS+=("$1"); shift ;;
    --variant) VENV_ARGS+=("$1" "$2"); shift 2 ;;
    -h|--help) sed -n '2,26p' "$0"; exit 0 ;;
    *) echo "不明な引数: $1（./setup.sh --help）" >&2; exit 2 ;;
  esac
done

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
step "2/4 モデルの選択（scripts/autoconfig.py）"
.venv/bin/python scripts/autoconfig.py
[[ $DETECT -eq 1 ]] && exit 0

# ---- 3. 取得 ----------------------------------------------------------------
step "3/4 モデルの取得（scripts/download.sh）"
if [[ $DOWNLOAD -eq 0 ]]; then
  echo "--no-download のため取得しない"
else
  # 取得の段だけは Hub につなぐ（scripts/run_job.sh はジョブに HF_HUB_OFFLINE=1 を付けるので外す。起動の段はオフラインのまま）
  PLAN=$(env -u HF_HUB_OFFLINE .venv/bin/python scripts/autoconfig.py --plan)
  eval "$PLAN"
  NEED=$((PLAN_GGUF_BYTES + PLAN_BASE_BYTES))
  if [[ $PLAN_GGUF_NEEDED -eq 0 && $PLAN_BASE_NEEDED -eq 0 ]]; then
    echo "取得済み（${PLAN_GGUF_FILE} とベースモデル）なので、取得しない"
  else
    echo "取得するもの（保存先 ${PLAN_CACHE_DIR}）:"
    [[ $PLAN_GGUF_NEEDED -eq 1 ]] && echo "  - DiT の GGUF ${PLAN_GGUF_FILE}: $(gb "$PLAN_GGUF_BYTES")"
    [[ $PLAN_BASE_NEEDED -eq 1 ]] && echo "  - ベースモデル Qwen/Qwen-Image-2.1（text encoder・VAE など。BF16 の DiT は除く）: $(gb "$PLAN_BASE_BYTES")"
    echo "  合計 $(gb "$NEED")（空き $(gb "$PLAN_FREE_BYTES")）。回線が 100 Mbps なら約 $((NEED * 8 / 100000000 / 60 + 1)) 分"
    # 取得途中の一時ファイルの分も見込み、1 GB の余裕を残す
    [[ $NEED -lt $((PLAN_FREE_BYTES - 1000000000)) ]] || die "ディスクの空きが足りません（要 $(gb "$NEED")＋余裕、空き $(gb "$PLAN_FREE_BYTES")）"
    if [[ $YES -eq 0 ]]; then
      [[ -t 0 ]] || die "取得には確認が要ります。端末から流すか、--yes を付けてください"
      read -r -p "取得しますか？ [Y/n] " ans
      [[ -z $ans || $ans =~ ^[Yy] ]] || { echo "取得をやめました（サーバーも起動しません）"; exit 1; }
    fi
    env -u HF_HUB_OFFLINE scripts/download.sh
  fi
fi

# ---- 4. サーバーの起動 --------------------------------------------------------
step "4/4 サーバーの起動（scripts/serve.sh、ポート ${PORT}）"
if [[ $SERVE -eq 0 ]]; then
  echo "--no-serve のため起動しない。起動するときは scripts/serve.sh ${PORT}"
  exit 0
fi
if health; then
  echo "ポート ${PORT} ではサーバーがすでに動いているので、起動しない（止めてから流し直すと、選び直した構成で起動する）"
  exit 0
fi
if [[ $BACKGROUND -eq 0 ]]; then
  echo "この端末で動かし続ける（Ctrl-C で止まる）。読み込みに 1 分ほどかかる。受付できるようになったら、別の端末で:"
  echo "  pnpm start:local                        # Web アプリ（http://localhost:3000。README のクイックスタート）"
  echo "  .venv/bin/python scripts/cli.py \"A ceramic teapot on a wooden table\""
  exec scripts/serve.sh "$PORT"
fi

mkdir -p logs
LOG="logs/serve-$(date +%Y%m%d-%H%M%S).log"
# 端末を閉じても止まらないよう、別のセッションで起動する
setsid scripts/serve.sh "$PORT" >"$LOG" 2>&1 < /dev/null &
PID=$!
echo "裏で起動した（PID ${PID}、ログ ${LOG}）。受付できるまで待つ…"
for _ in $(seq 1 120); do  # 最大 10 分
  if health; then
    echo "受付できるようになった: http://127.0.0.1:${PORT}"
    echo "止めるとき: kill ${PID}"
    echo "Web アプリ: pnpm start:local（http://localhost:3000。README のクイックスタート）"
    exit 0
  fi
  kill -0 "$PID" 2>/dev/null || { tail -n 20 "$LOG" >&2; die "サーバーが起動中に終了しました（ログ ${LOG}）"; }
  sleep 5
done
die "10 分待っても受付できるようになりませんでした（ログ ${LOG}。サーバーは動いたままなので、止めるときは kill ${PID}）"
