#!/usr/bin/env bash
# vLLM と Web アプリを systemd のサービスにする（Linux だけ。任意）。
# 停電などで端末が再起動しても、ログインを待たずに自動で起動する。
#
#   atelier-vllm.service  scripts/serve.sh（vLLM。GPU を使う）。メモリ上限は scripts/run_job.sh と同じ
#   atelier-web.service   pnpm start:local と同じ（db のコンテナ → next build → api・web）。db は止めない（--keep-db）
#
# unit は /etc/systemd/system に置き、この利用者の権限で動かす（User=）。ログインセッションの外で動くので、
# デスクトップの systemd-oomd に巻き込まれない（doc/setup.md「長いジョブを systemd で動かす」）。sudo の権限が要る。
#
# 使い方: scripts/service.sh <コマンド> [vllm|web|all] [オプション]   対象の既定は all
#   install    unit を書き、起動時に自動で起こす（enable）。--now で今すぐ起こす。--no-enable で unit を書くだけ
#   uninstall  止めて、unit を消す
#   start・stop・restart・status
#   logs       ログを追う（journalctl -f。対象は vllm か web を 1 つ）
#   print      書き込む unit の中身を出すだけ（何も変えない）
# オプション:
#   --port N   vLLM のポート（既定 8091）
#   --gpu N    vLLM が使う GPU（nvidia-smi の番号。複数なら 0,1）。CUDA_VISIBLE_DEVICES として unit に書く
#              （環境変数 ATELIER_GPU でも指定できる。#147）
#
# install のときの環境変数は unit に書き写す（あとで変えるときは install し直す）:
#   vLLM: ATELIER_MODEL_TYPE・QWEN_MODE・QWEN_MODEL・QWEN_QUANT・QWEN_OFFLOAD・QWEN_TE_QUANT・QWEN_TE_GGUF・QWEN_PREFIX_KV・QWEN_SERVE_ARGS・CUDA_VISIBLE_DEVICES・CUDA_DEVICE_ORDER・ATELIER_ALLOW_BUSY_GPU・GGUF・HOST・HF_HOME・HF_HUB_CACHE、
#         メモリ上限 MEM_HIGH（既定 44G）・MEM_MAX（48G）・MEM_SWAP_MAX（infinity）
#   Web:  FRONTEND_HOST・FRONTEND_PORT・API_HOST・API_PORT・DB_PORT・VLLM_URL・COMPOSE_PROJECT_NAME
#   PATH と HOME も書き写す（systemd の既定の PATH には node・pnpm・uv が無いため）
set -euo pipefail
cd "$(dirname "$0")/.."
ROOT=$PWD

# unit の名前の頭。確かめるときに本物と分けるため（ふつうは変えない）
PREFIX=${ATELIER_SERVICE_PREFIX:-atelier}
UNIT_DIR=${ATELIER_UNIT_DIR:-/etc/systemd/system}
VLLM_ENV=(ATELIER_MODEL_TYPE QWEN_MODE QWEN_MODEL QWEN_QUANT QWEN_OFFLOAD QWEN_TE_QUANT QWEN_TE_GGUF QWEN_PREFIX_KV QWEN_SERVE_ARGS CUDA_VISIBLE_DEVICES CUDA_DEVICE_ORDER ATELIER_ALLOW_BUSY_GPU GGUF HOST HF_HOME HF_HUB_CACHE)
WEB_ENV=(FRONTEND_HOST FRONTEND_PORT API_HOST API_PORT DB_PORT VLLM_URL COMPOSE_PROJECT_NAME)

usage() { sed -n '2,27p' "$0" | sed 's/^# \{0,1\}//'; }
die() { echo "エラー: $*" >&2; exit 1; }

CMD=${1:-}
[[ -z $CMD || $CMD == -h || $CMD == --help ]] && { usage; exit 0; }
shift
TARGET=all
PORT=8091
NOW=0
ENABLE=1
while [[ $# -gt 0 ]]; do
  case "$1" in
    vllm|web|all) TARGET=$1; shift ;;
    --port) PORT=${2:?--port にポートを指定してください}; shift 2 ;;
    --gpu) ATELIER_GPU=${2:?--gpu に GPU の番号を指定してください}; shift 2 ;;
    --now) NOW=1; shift ;;
    --no-enable) ENABLE=0; shift ;;
    -h|--help) usage; exit 0 ;;
    *) die "不明な引数: $1（scripts/service.sh --help）" ;;
  esac
done
[[ $PORT =~ ^[0-9]+$ ]] || die "--port は数字で指定してください: $PORT"
# 使う GPU（setup.sh の --gpu と同じ）。CUDA の番号を nvidia-smi の番号にそろえる
if [[ -n ${ATELIER_GPU:-} ]]; then
  [[ $ATELIER_GPU =~ ^[0-9]+(,[0-9]+)*$ ]] || die "--gpu は nvidia-smi の番号（0、1 など。複数なら 0,1）で指定してください: $ATELIER_GPU"
  export CUDA_VISIBLE_DEVICES=$ATELIER_GPU CUDA_DEVICE_ORDER=PCI_BUS_ID
fi

[[ $(uname -s) == Linux ]] || die "Linux だけで使えます"
command -v systemctl >/dev/null || die "systemd（systemctl）が見つかりません"
# root で流すと User=root の unit になり、HOME・PATH も root のものになる
[[ $EUID -ne 0 ]] || die "sudo を付けずに、サービスを動かす利用者で流してください（中で sudo を使います）"

case $TARGET in
  all) NAMES=(vllm web) ;;
  *) NAMES=("$TARGET") ;;
esac
unit() { echo "${PREFIX}-$1.service"; }
units() { for n in "${NAMES[@]}"; do unit "$n"; done; }

# Environment= の 1 行。値は二重引用符で囲む（systemd の書き方。\ と " はエスケープする）
env_line() {
  local v=${2//\\/\\\\}
  v=${v//\"/\\\"}
  printf 'Environment="%s=%s"\n' "$1" "$v"
}
env_lines() {
  env_line HOME "$HOME"
  env_line PATH "$PATH"
  local k
  for k in "$@"; do
    [[ -n ${!k:-} ]] && env_line "$k" "${!k}"
  done
  return 0
}

render_vllm() {
  cat <<EOF
# scripts/service.sh が書いた unit（書き直すときは scripts/service.sh install vllm）
[Unit]
Description=Atelier with Qwen: vLLM server (port ${PORT})
Documentation=file://${ROOT}/doc/setup.md
Wants=network-online.target
After=network-online.target nvidia-persistenced.service
# 起動に失敗し続けるときは、10 分に 5 回で諦める（GPU が無い・モデルが無いなど）
StartLimitIntervalSec=600
StartLimitBurst=5

[Service]
Type=simple
User=$(id -un)
Group=$(id -gn)
WorkingDirectory=${ROOT}
$(env_lines "${VLLM_ENV[@]}")
Environment="HF_HUB_OFFLINE=1"
ExecStart=${ROOT}/scripts/serve.sh ${PORT}
Restart=on-failure
RestartSec=30
TimeoutStopSec=60
MemoryHigh=${MEM_HIGH:-44G}
MemoryMax=${MEM_MAX:-48G}
MemorySwapMax=${MEM_SWAP_MAX:-infinity}

[Install]
WantedBy=multi-user.target
EOF
}

render_web() {
  local node
  node=$(command -v node) || die "node が見つかりません（README の「道具をそろえる」）"
  for tool in pnpm uv docker; do
    command -v "$tool" >/dev/null || die "$tool が見つかりません（README の「道具をそろえる」）"
  done
  cat <<EOF
# scripts/service.sh が書いた unit（書き直すときは scripts/service.sh install web）
[Unit]
Description=Atelier with Qwen: Web app (pnpm start:local)
Documentation=file://${ROOT}/doc/setup.md
Wants=network-online.target
After=network-online.target docker.service
Requires=docker.service
StartLimitIntervalSec=600
StartLimitBurst=5

[Service]
Type=simple
User=$(id -un)
Group=$(id -gn)
WorkingDirectory=${ROOT}
$(env_lines "${WEB_ENV[@]}")
# 起動のたびに next build する（コードを更新したら restart するだけで反映する）。
# db のコンテナは止めない（start:dev と共有していて、compose の restart: unless-stopped で起動時に戻る）
ExecStart=${node} ${ROOT}/scripts/local.mjs --keep-db
# local.mjs が SIGTERM を受けて api・web を止める。残ったものは TimeoutStopSec のあとに SIGKILL
KillMode=mixed
# api・web のどれかが落ちると local.mjs は全部止めて終わるので、終わり方によらず起こし直す
Restart=always
RestartSec=10
TimeoutStopSec=30

[Install]
WantedBy=multi-user.target
EOF
}

render() { "render_$1"; }

install_units() {
  local n tmp
  if [[ " ${NAMES[*]} " == *" web "* ]]; then
    id -nG | tr ' ' '\n' | grep -qx docker \
      || die "この利用者は docker グループに入っていません（sudo なしで docker compose を使えるようにしてください）"
    [[ -f .env ]] || die ".env がありません（doc/setup.md の「.env を作る」）"
  fi
  if [[ " ${NAMES[*]} " == *" vllm "* ]]; then
    [[ -x .venv/bin/vllm ]] || die ".venv に vLLM がありません。先に ./setup.sh --no-serve で構築とモデルの取得を済ませてください"
  fi
  for n in "${NAMES[@]}"; do
    tmp=$(mktemp)
    render "$n" >"$tmp"
    sudo install -m 0644 "$tmp" "${UNIT_DIR}/$(unit "$n")"
    rm -f "$tmp"
    echo "書いた: ${UNIT_DIR}/$(unit "$n")"
  done
  sudo systemctl daemon-reload
  # systemd-logind は既定（RemoveIPC=yes）で、利用者の最後のログインが終わると、その利用者の共有メモリとセマフォを消す。
  # サービスも同じ利用者で動くので、ssh を抜けたときなどに vLLM の worker 間の共有メモリが消えて落ちる（複数 GPU で確認、2026-11-10）。
  # linger にすると、ログインしていなくても利用者が居続ける扱いになり、消されない
  if [[ $(loginctl show-user "$(id -un)" -p Linger --value 2>/dev/null) != yes ]]; then
    sudo loginctl enable-linger "$(id -un)"
    echo "linger を有効にした（ログアウトしても共有メモリを消さないため。やめるときは sudo loginctl disable-linger $(id -un)）"
  fi
  if [[ $ENABLE -eq 1 ]]; then
    sudo systemctl enable $(units)
    echo "起動時に自動で起こします（やめるときは sudo systemctl disable $(units | xargs)）"
  fi
  if [[ $NOW -eq 1 ]]; then
    sudo systemctl restart $(units)
    echo "起こしました。様子は scripts/service.sh status・scripts/service.sh logs <vllm|web> で見ます"
  else
    echo "今は起こしていません。起こすときは scripts/service.sh start ${TARGET}"
  fi
}

uninstall_units() {
  local n path
  for n in "${NAMES[@]}"; do
    path="${UNIT_DIR}/$(unit "$n")"
    if [[ ! -f $path ]]; then
      echo "入っていない: $(unit "$n")"
      continue
    fi
    sudo systemctl disable --now "$(unit "$n")" || true
    sudo rm -f "$path"
    echo "消した: $path"
  done
  sudo systemctl daemon-reload
}

case $CMD in
  install) install_units ;;
  uninstall) uninstall_units ;;
  start|stop|restart) sudo systemctl "$CMD" $(units) ;;
  status) systemctl status --no-pager $(units) || true ;;
  logs)
    [[ ${#NAMES[@]} -eq 1 ]] || die "logs は vllm か web を 1 つ指定してください"
    exec journalctl -u "$(unit "${NAMES[0]}")" -f -n 100 ;;
  print) for n in "${NAMES[@]}"; do echo "# ---- $(unit "$n")"; render "$n"; done ;;
  *) die "不明なコマンド: $CMD（scripts/service.sh --help）" ;;
esac
