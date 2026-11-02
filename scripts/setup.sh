#!/usr/bin/env bash
# 仮想環境を作り、requirements.txt の固定バージョンを入れる
set -euo pipefail
cd "$(dirname "$0")/.."
uv venv --python 3.12 .venv
uv pip install --python .venv/bin/python -r requirements.txt
.venv/bin/python -c "import vllm, vllm_omni, vllm_gguf_plugin, torch; print('vllm', vllm.__version__, '/ vllm-omni', vllm_omni.__version__, '/ torch', torch.__version__, '/ cuda', torch.cuda.is_available())"
