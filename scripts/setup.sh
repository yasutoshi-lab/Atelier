#!/usr/bin/env bash
# 推論環境（.venv）を端末に合わせて構築する。
#
# 端末によって最適な版が変わるもの（vLLM・PyTorch とその CUDA 依存ライブラリ）は、
# NVIDIA ドライバが対応する CUDA の版から次のように選ぶ。
#
#   ドライバの対応 CUDA | 選ぶ版  | vLLM 0.32.0 の取得元                | PyTorch 2.13.0
#   13.0 以上           | cu130   | PyPI（標準版は CUDA 13.0 ビルド）   | download.pytorch.org/whl/cu130
#   12.0〜12.9          | cu129   | GitHub リリースの +cu129 版         | download.pytorch.org/whl/cu129
#   12.0 未満           | 中止    | （vLLM 0.32.0 の配布物が無い）
#
# CUDA 12.0〜12.8 のドライバは、CUDA のマイナーバージョン互換で cu129 を動かす（警告を出す）。
# 端末に依存しないもの（vllm-omni・GGUF プラグイン・パッチ等）は requirements.txt で固定する。
#
# 使い方:
#   scripts/setup.sh                 # 判別して構築（既存の .venv があれば、選んだ版と食い違うときだけ作り直す）
#   scripts/setup.sh --detect        # 判別結果だけ表示して終了
#   scripts/setup.sh --variant cu129 # 版を手動で指定
#   scripts/setup.sh --recreate      # .venv を作り直す
#   scripts/setup.sh --reinstall     # .venv は残し、インストールと確認をやり直す
#   scripts/setup.sh --dry-run       # 依存解決だけ行い、インストールしない
#
# 既存の .venv が同じ版・同じ依存（requirements.txt・plugin/pyproject.toml・vLLM の指定）で作られていれば、
# インストールと確認を飛ばしてすぐ終わる（./setup.sh を 2 回目以降に流したとき）。
set -euo pipefail
cd "$(dirname "$0")/.."

VLLM_VERSION=0.32.0
PYTHON_VERSION=3.12
MIN_COMPUTE_CAP=8.0   # BF16 が必要（Ampere 以降）
# これより古い uv は、--torch-backend cu129 で torchcodec を PyTorch のインデックスから取らず、
# PyPI の CUDA 13 向けの版を入れてしまう（#117。0.10.8 以前で確認）
MIN_UV_VERSION=0.10.9
VENV=.venv

VARIANT=""
DETECT_ONLY=0
RECREATE=0
DRY_RUN=0
REINSTALL=0
while [[ $# -gt 0 ]]; do
  case "$1" in
    --variant) VARIANT=$2; shift 2 ;;
    --detect) DETECT_ONLY=1; shift ;;
    --recreate) RECREATE=1; shift ;;
    --dry-run) DRY_RUN=1; shift ;;
    --reinstall) REINSTALL=1; shift ;;
    -h|--help) sed -n '2,26p' "$0"; exit 0 ;;
    *) echo "不明な引数: $1" >&2; exit 2 ;;
  esac
done

die() { echo "エラー: $*" >&2; exit 1; }
warn() { echo "警告: $*" >&2; }
ver_ge() { [[ "$(printf '%s\n%s\n' "$2" "$1" | sort -V | head -1)" == "$2" ]]; }  # $1 >= $2

# ---- 端末の判別 -----------------------------------------------------------
ARCH=$(uname -m)
[[ "$ARCH" == "x86_64" || "$ARCH" == "aarch64" ]] || die "未対応のアーキテクチャです: $ARCH"
[[ -f /etc/nv_tegra_release ]] && die "Jetson（L4T）は vLLM の配布物の対象外です"

GLIBC=$(getconf GNU_LIBC_VERSION 2>/dev/null | awk '{print $2}')
[[ -n "$GLIBC" ]] || die "glibc の版を取得できません（glibc 以外の libc は対象外）"
ver_ge "$GLIBC" 2.28 || die "glibc $GLIBC は古すぎます（配布物は manylinux_2_28 以上）"

command -v uv >/dev/null || die "uv が見つかりません（https://docs.astral.sh/uv/ の手順で入れてください）"
UV_VERSION=$(uv --version | awk '{print $2}')
ver_ge "$UV_VERSION" "$MIN_UV_VERSION" \
  || die "uv $UV_VERSION は古すぎます（$MIN_UV_VERSION 以上が必要）。uv self update で更新してください（pip などで入れた uv は、入れた方法で更新）"
TOOLKIT_NOTE="CUDA Toolkit は不要（CUDA ランタイムは .venv に入る）。必要なのは NVIDIA ドライバだけ。"
nvidia_on_pci() {  # PCI に NVIDIA のディスプレイ／3D コントローラがあるか
  local d
  for d in /sys/bus/pci/devices/*; do
    [[ "$(cat "$d/vendor" 2>/dev/null)" == 0x10de && "$(cat "$d/class" 2>/dev/null)" == 0x03* ]] && return 0
  done
  return 1
}
if ! command -v nvidia-smi >/dev/null; then
  if nvidia_on_pci; then
    die "NVIDIA GPU はありますが、NVIDIA ドライバがインストールされていないため使えません（nvidia-smi が見つかりません）。ドライバを入れてから再実行してください。$TOOLKIT_NOTE"
  fi
  die "GPU デバイスが検出できませんでした。NVIDIA GPU と NVIDIA ドライバが必要です（nvidia-smi が見つからず、PCI にも NVIDIA のデバイスがありません）。$TOOLKIT_NOTE"
fi
if ! SMI_OUT=$(nvidia-smi 2>&1); then
  die "GPU デバイスが検出できませんでした。NVIDIA ドライバと通信できません（ドライバが読み込まれていない、更新後に再起動していない、などが考えられます）。nvidia-smi: $(printf '%s\n' "$SMI_OUT" | awk 'NF{print; exit}')"
fi
[[ -n "$(nvidia-smi --query-gpu=index --format=csv,noheader 2>/dev/null)" ]] \
  || die "GPU デバイスが検出できませんでした（ドライバは動いていますが、GPU が 1 枚も見えません）"
DRIVER=$(nvidia-smi --query-gpu=driver_version --format=csv,noheader | awk 'NR==1')
# ドライバ 620 以降は「CUDA UMD Version: 13.5」と表示する（それより前は「CUDA Version: 13.0」）
DRIVER_CUDA=$(printf '%s\n' "$SMI_OUT" | grep -oE 'CUDA (UMD )?Version: [0-9]+\.[0-9]+' | awk 'NR==1{print $NF}' || true)
[[ -n "$DRIVER_CUDA" ]] || die "ドライバの対応 CUDA を取得できません"
GPUS=$(nvidia-smi --query-gpu=name,compute_cap,memory.total --format=csv,noheader)
MIN_CC=$(nvidia-smi --query-gpu=compute_cap --format=csv,noheader | sort -V | awk 'NR==1')

if [[ -z "$VARIANT" ]]; then
  if ver_ge "$DRIVER_CUDA" 13.0; then
    VARIANT=cu130
  elif ver_ge "$DRIVER_CUDA" 12.0; then
    VARIANT=cu129
    ver_ge "$DRIVER_CUDA" 12.9 || warn "ドライバの対応 CUDA が $DRIVER_CUDA です。cu129 をマイナーバージョン互換で動かします（動かない場合はドライバを 575 以上に更新）"
  else
    die "ドライバの対応 CUDA $DRIVER_CUDA では vLLM $VLLM_VERSION を動かせません（12.0 以上が必要）"
  fi
fi
case "$VARIANT" in
  cu130) VLLM_SPEC="vllm==${VLLM_VERSION}" ;;
  cu129) VLLM_SPEC="vllm @ https://github.com/vllm-project/vllm/releases/download/v${VLLM_VERSION}/vllm-${VLLM_VERSION}%2Bcu129-cp38-abi3-manylinux_2_28_${ARCH}.whl" ;;
  *) die "未対応の --variant: $VARIANT（cu129 / cu130）" ;;
esac
[[ "$VARIANT" == cu130 ]] && ! ver_ge "$DRIVER_CUDA" 13.0 && die "cu130 にはドライバの対応 CUDA 13.0 以上（ドライバ 580 以上）が必要です（現在 $DRIVER_CUDA）"

echo "== 端末"
echo "  host=$(hostname) arch=$ARCH glibc=$GLIBC driver=$DRIVER (CUDA $DRIVER_CUDA)"
echo "$GPUS" | sed 's/^/  GPU: /'
echo "== 選んだ版: $VARIANT（vLLM $VLLM_VERSION / PyTorch は $VARIANT ビルド）"

ver_ge "$MIN_CC" "$MIN_COMPUTE_CAP" || die "compute capability $MIN_CC の GPU は対象外です（BF16 のため $MIN_COMPUTE_CAP 以上が必要）"
[[ $DETECT_ONLY -eq 1 ]] && exit 0

# ---- .venv の構築 ---------------------------------------------------------
PROFILE=$VENV/device-profile.json
if [[ -d $VENV && $RECREATE -eq 0 && $DRY_RUN -eq 0 && -f $PROFILE ]]; then
  OLD=$(python3 -c "import json;print(json.load(open('$PROFILE')).get('variant',''))" 2>/dev/null || true)
  if [[ "$OLD" != "$VARIANT" ]]; then
    echo "既存の .venv は $OLD 用のため作り直します"
    RECREATE=1
  fi
fi
# 依存の指定が前回と同じなら、インストールと確認を飛ばす
INSTALL_KEY=$(cat requirements.txt plugin/pyproject.toml <(printf '%s\n' "$VARIANT" "$VLLM_SPEC") | sha256sum | cut -c1-16)
if [[ -d $VENV && -f $PROFILE && $RECREATE -eq 0 && $REINSTALL -eq 0 && $DRY_RUN -eq 0 ]]; then
  OLD_KEY=$(python3 -c "import json;print(json.load(open('$PROFILE')).get('install_key',''))" 2>/dev/null || true)
  if [[ "$OLD_KEY" == "$INSTALL_KEY" ]]; then
    echo "== .venv は構築済み（$VARIANT・依存も前回と同じ）なので、そのまま使う（やり直すときは --reinstall）"
    exit 0
  fi
fi
if [[ $DRY_RUN -eq 0 ]]; then
  [[ $RECREATE -eq 1 ]] && rm -rf "$VENV"
  [[ -d $VENV ]] || uv venv --python "$PYTHON_VERSION" "$VENV"
fi

# vLLM・PyTorch 系は --torch-backend で選んだ CUDA 版の PyTorch インデックスから取る
INSTALL=(uv pip install --python "$VENV/bin/python" --torch-backend "$VARIANT" "$VLLM_SPEC" -r requirements.txt)
if [[ $DRY_RUN -eq 1 ]]; then
  # 既存の .venv だと入っている torch が版違いでも要件を満たしたことになるので、空の一時 venv で解決する
  TMP_VENV=$(mktemp -d)
  trap 'rm -rf "$TMP_VENV"' EXIT
  uv venv -q --python "$PYTHON_VERSION" "$TMP_VENV"
  uv pip install --python "$TMP_VENV/bin/python" --torch-backend "$VARIANT" "$VLLM_SPEC" -r requirements.txt --dry-run 2>&1 \
    | grep -E 'Would install|^ \+ (vllm|torch|torchvision|torchaudio|nvidia-cuda-runtime|flashinfer)' || true
  exit 0
fi
"${INSTALL[@]}"

# 古い uv（#117）で作った .venv には、PyPI の CUDA 13 向けの torchcodec が入っていることがある。
# 要件（torchcodec>=0.14）は満たすので上のインストールでは入れ替わらない。cu129 版でなければ入れ直す
if [[ "$VARIANT" == cu129 ]]; then
  TORCHCODEC=$("$VENV/bin/python" -c 'import importlib.metadata as m; print(m.version("torchcodec"))' 2>/dev/null || true)
  if [[ -n "$TORCHCODEC" && "$TORCHCODEC" != *+cu129 ]]; then
    echo "== torchcodec $TORCHCODEC は cu129 版ではないので入れ直す"
    uv pip install --python "$VENV/bin/python" --torch-backend "$VARIANT" --reinstall-package torchcodec torchcodec
  fi
fi

# ---- 確認と記録 -----------------------------------------------------------
"$VENV/bin/python" - "$VARIANT" "$DRIVER" "$DRIVER_CUDA" "$INSTALL_KEY" <<'EOF'
import json, platform, socket, sys
import torch, vllm, vllm_omni, vllm_gguf_plugin  # noqa: F401
variant, driver, driver_cuda, install_key = sys.argv[1:5]
assert torch.cuda.is_available(), "torch から GPU が見えません"
torch.ones(1024, 1024, device="cuda", dtype=torch.bfloat16).matmul(torch.ones(1024, 1024, device="cuda", dtype=torch.bfloat16))
torch.cuda.synchronize()
profile = {
    "host": socket.gethostname(),
    "variant": variant,
    "driver": driver,
    "driver_cuda": driver_cuda,
    "gpus": [{"name": torch.cuda.get_device_name(i), "compute_capability": ".".join(map(str, torch.cuda.get_device_capability(i)))} for i in range(torch.cuda.device_count())],
    "python": platform.python_version(),
    "torch": torch.__version__,
    "torch_cuda": torch.version.cuda,
    "vllm": vllm.__version__,
    "vllm_omni": vllm_omni.__version__,
    "install_key": install_key,  # 依存の指定のハッシュ。同じなら次回はインストールを飛ばす
}
json.dump(profile, open(".venv/device-profile.json", "w"), ensure_ascii=False, indent=2)
print("== 確認 OK")
for k in ("variant", "torch", "torch_cuda", "vllm", "vllm_omni"):
    print(f"  {k}={profile[k]}")
EOF
