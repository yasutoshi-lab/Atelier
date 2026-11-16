#!/usr/bin/env bash
# issue に貼るための環境情報を集めて表示する（vLLM の collect_env.py に相当）。
#
# OS・CPU・RAM・GPU・ドライバ、.venv のパッケージの版、リポジトリのコミット、
# QWEN_*・ATELIER_MODEL_TYPE の環境変数、scripts/autoconfig.py の選択結果を出す。
# ホスト名は出さず、ホームディレクトリのパスは ~ に置き換える。
# 何かが取れなくても止まらず、その項目に「取得できません」と出す。
#
# 使い方:
#   scripts/collect_env.sh            # 表示する（そのまま issue の「Your current environment」に貼る）
#   scripts/collect_env.sh | xclip    # などでコピーする
set -uo pipefail
cd "$(dirname "$0")/.."

VENV_PY=.venv/bin/python
NA="取得できません"

mask() { sed -e "s#${HOME}#~#g"; }
row() { printf '%-22s: %s\n' "$1" "${2:-$NA}"; }

{
echo "== システム =="
if [[ -r /etc/os-release ]]; then
  row "OS" "$(. /etc/os-release && echo "${PRETTY_NAME:-}")"
else
  row "OS" ""
fi
row "Kernel" "$(uname -r 2>/dev/null)"
row "Arch" "$(uname -m 2>/dev/null)"
row "glibc" "$(ldd --version 2>/dev/null | awk 'NR==1{print $NF}')"
row "CPU" "$(awk -F': ' '/^model name/{print $2; exit}' /proc/cpuinfo 2>/dev/null) ($(nproc 2>/dev/null) スレッド)"
row "RAM" "$(awk '/^MemTotal/{printf "%.1f GiB", $2/1024/1024}' /proc/meminfo 2>/dev/null)"
row "Swap" "$(awk '/^SwapTotal/{printf "%.1f GiB", $2/1024/1024}' /proc/meminfo 2>/dev/null)"

echo
echo "== GPU =="
if command -v nvidia-smi >/dev/null && SMI_OUT=$(nvidia-smi 2>&1); then
  row "Driver" "$(nvidia-smi --query-gpu=driver_version --format=csv,noheader 2>/dev/null | awk 'NR==1')"
  # ドライバ 620 以降は「CUDA UMD Version: 13.5」と表示する（それより前は「CUDA Version: 13.0」）
  row "Driver CUDA" "$(printf '%s\n' "$SMI_OUT" | grep -oE 'CUDA (UMD )?Version: [0-9]+\.[0-9]+' | awk 'NR==1{print $NF}')"
  nvidia-smi --query-gpu=index,name,compute_cap,memory.total,memory.used --format=csv,noheader 2>/dev/null \
    | while IFS= read -r line; do row "GPU" "$line"; done
else
  row "nvidia-smi" "$NA（ドライバが無いか、ドライバと通信できません）"
fi

echo
echo "== Python・パッケージ =="
row "uv" "$(uv --version 2>/dev/null)"
if [[ -x $VENV_PY ]]; then
  row "Python (.venv)" "$($VENV_PY -c 'import sys; print(sys.version.split()[0])' 2>/dev/null)"
  $VENV_PY - <<'EOF' 2>/dev/null || row "Packages" "$NA"
from importlib.metadata import PackageNotFoundError, version

for name in ["vllm", "vllm-omni", "vllm-gguf-plugin", "qwen21-gguf-patch", "torch", "triton",
             "transformers", "diffusers", "gguf", "huggingface_hub", "pillow-heif"]:
    try:
        v = version(name)
    except PackageNotFoundError:
        v = "未インストール"
    print(f"{name:<22}: {v}")
try:
    import torch
    print(f"{'torch CUDA':<22}: {torch.version.cuda} (available={torch.cuda.is_available()})")
except Exception as e:  # noqa: BLE001
    print(f"{'torch CUDA':<22}: 取得できません（{type(e).__name__}）")
EOF
else
  row "Python (.venv)" "$NA（.venv がありません。scripts/setup.sh を実行してください）"
fi

echo
echo "== リポジトリ =="
row "Branch" "$(git rev-parse --abbrev-ref HEAD 2>/dev/null)"
row "Commit" "$(git log -1 --format='%h %cs %s' 2>/dev/null)"
DIRTY=$(git status --porcelain 2>/dev/null | wc -l)
row "Uncommitted changes" "${DIRTY} ファイル"

echo
echo "== 環境変数 (QWEN_*・ATELIER_MODEL_TYPE) =="
QWEN_VARS=$(env | grep -E '^(QWEN_|ATELIER_MODEL_TYPE=)' | sort)
if [[ -n $QWEN_VARS ]]; then printf '%s\n' "$QWEN_VARS"; else echo "（設定なし）"; fi

echo
echo "== scripts/autoconfig.py の選択 =="
python3 scripts/autoconfig.py --env 2>&1 || echo "$NA"
} | mask
