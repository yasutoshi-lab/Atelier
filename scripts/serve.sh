#!/usr/bin/env bash
# OpenAI 互換サーバー（/v1/images/generations）を起動する。
# モデル種別は --model-type（環境変数 ATELIER_MODEL_TYPE）で選ぶ。qwen（Qwen-Image-2.1。既定）か minimax（MiniMax-H3-Image。#136）。
# minimax は DiT・TE とも GGUF で読む（プラグインの h3_gguf.py、#91）。6 ステップ固定で CFG・ネガティブプロンプトは使えない。
# minimax-video（MiniMax-H3。動画＋音声、/v1/videos。#160）も DiT・TE を GGUF で読む。同梱の VAE のコードを読むので
# --trust-remote-code を付け、ロードが長い（HDD で 10 分ほど。#158）ので起動待ちの上限を ATELIER_INIT_TIMEOUT 秒（既定 3600）に延ばす。
# qwen のモデル（DiT の GGUF）は既定で Turbo 版。UC 版にするときは環境変数 QWEN_MODEL=uc を設定する。
# 量子化（DiT・TE）とオフロード方式は scripts/autoconfig.py が、環境変数 QWEN_MODE（accuracy / balance。既定 balance）の
# 予算（RAM・VRAM の総容量の割合）に収まるものの中から、画質のもっとも高いものを選ぶ（#103）。収まるものが無ければ止まる。
# 固定したいときは環境変数 QWEN_QUANT（Turbo 版は BF16 / Q8_0 / Q6_K / Q5_K_M / Q4_K_M / IQ4_XS / IQ3_S / IQ3_XXS / IQ2_S / IQ2_XS、
# UC 版は BF16 / Q8_0 / Q6_K / Q5_K_M / Q4_K_M / Q4_0）と
# QWEN_OFFLOAD（none / te-layer / full-layer）を設定する。QWEN_TE_QUANT（Q8_0 など。Turbo 版のみ）で text encoder も GGUF にできる。
# 量子化は取得済み（HF キャッシュにある）ものから選び、GGUF はキャッシュ内のパスで渡す。
# repo/file.gguf の形で渡すと起動のたびに Hub へ問い合わせ、配布元の改名・差し替え（#5）で失敗するうえ、
# キャッシュの refs/main が書き換わる（#6）。別の GGUF を使うときは環境変数 GGUF にパスを指定する。
# 完全精度（BF16）の DiT を使うときは、GGUF の代わりに環境変数 QWEN_TRANSFORMER_DIR に diffusers 形式の transformer の
# ディレクトリ（公式の Qwen/Qwen-Image-2.1-Turbo の transformer/）を指定し、QWEN_OFFLOAD も指定する（bench/ の計測用）。
# Turbo 版は、重み（DiT・TE・TE のビジョン部・VAE）をすべて GGUF のリポジトリから読む。ベースモデル（Qwen/Qwen-Image-2.1）から
# 読むのは設定類だけで、両者を並べたパイプラインのディレクトリ（outputs/pipelines/）を vLLM に渡す（autoconfig.pipeline_dir）。
# 起動した構成（モデル・量子化・オフロード方式・PID・ポート）は logs/server.json に書く（Web アプリの Backend が読む）。
# 待ち受けるアドレスは環境変数 HOST（既定 127.0.0.1。コンテナ（docker/Dockerfile.vllm）では 0.0.0.0）。
# 使い方: scripts/serve.sh [--model-type qwen|minimax|minimax-video] [PORT]   PORT の既定は 8091
set -euo pipefail
cd "$(dirname "$0")/.."
while [[ $# -gt 0 ]]; do
  case "$1" in
    --model-type) export ATELIER_MODEL_TYPE=${2:-}; shift 2 ;;
    --model-type=*) export ATELIER_MODEL_TYPE=${1#--model-type=}; shift ;;
    *) break ;;
  esac
done
PORT=${1:-8091}
HOST=${HOST:-127.0.0.1}
# CUDA の番号を nvidia-smi の番号にそろえる（CUDA_VISIBLE_DEVICES=1 が nvidia-smi の 1 番を指すように。#147）
export CUDA_DEVICE_ORDER=${CUDA_DEVICE_ORDER:-PCI_BUS_ID}
# 使う GPU をほかのプロセスが使っていれば、ロードの前に止まる（#147。ATELIER_ALLOW_BUSY_GPU=1 なら警告だけ）。
# setup.sh から起動したときは setup.sh が確かめ済み（ATELIER_GPU_CHECKED=1）
if [[ ${ATELIER_GPU_CHECKED:-0} != 1 ]]; then
  .venv/bin/python scripts/autoconfig.py --check-gpu || exit 1
fi
echo "[serve] gpu=${CUDA_VISIBLE_DEVICES:-既定（0 番）}" >&2

if [[ -n ${QWEN_TRANSFORMER_DIR:-} ]]; then
  [[ ${ATELIER_MODEL_TYPE:-qwen} == qwen ]] || { echo "[serve] QWEN_TRANSFORMER_DIR は qwen（Qwen-Image-2.1）でだけ使えます" >&2; exit 1; }
  # 完全精度の DiT。量子化の自動選択はせず、オフロード方式は指定されたものを使う
  [[ -f $QWEN_TRANSFORMER_DIR/config.json ]] || { echo "[serve] QWEN_TRANSFORMER_DIR に transformer の config.json がありません: $QWEN_TRANSFORMER_DIR" >&2; exit 1; }
  OFFLOAD=${QWEN_OFFLOAD:?QWEN_TRANSFORMER_DIR を使うときは QWEN_OFFLOAD（none / te-layer / full-layer）を指定してください}
  OFFLOAD_CONFIG=$(.venv/bin/python -c 'import json, sys; sys.path.insert(0, "scripts"); import autoconfig as a; c = a.MODE_OFFLOAD_CONFIG[sys.argv[1]]; print(json.dumps(c) if c else "")' "$OFFLOAD")
  MODEL_TYPE=qwen MODEL=turbo QUANT=BF16 GGUF="" RUN_MODE="" BASE_REPO=Qwen/Qwen-Image-2.1
  # TE は GGUF の BF16（ベースモデルの TE の safetensors は取得しない）
  TE_QUANT=BF16
  if [[ -z ${QWEN_TE_GGUF:-} ]]; then
    QWEN_TE_GGUF=$(.venv/bin/python -c 'import sys; sys.path.insert(0, "scripts"); import autoconfig as a; p = a.local_gguf(a.te_quant_choice("turbo", "BF16")[1], "turbo"); print(p or "")')
    [[ -n $QWEN_TE_GGUF ]] || { echo "[serve] TE の GGUF（BF16）がキャッシュにありません。QWEN_TE_QUANT=BF16 scripts/download.sh で取得してください" >&2; exit 1; }
    export QWEN_TE_GGUF
  fi
  echo "[serve] model=${MODEL} quant=${QUANT} offload=${OFFLOAD} transformer=${QWEN_TRANSFORMER_DIR} text_encoder=${QWEN_TE_GGUF}" >&2
else
  # まだ起動できないモデル種別なら、GGUF の有無を見る前に理由を出して止まる（#136）
  SERVE_NOTE=$(.venv/bin/python -c 'import sys; sys.path.insert(0, "scripts"); import autoconfig as a; print(a.get_model_type().serve_note)')
  [[ -z $SERVE_NOTE ]] || { echo "[serve] ${SERVE_NOTE}" >&2; exit 1; }
  CFG=$(.venv/bin/python scripts/autoconfig.py --env --local)   # 検出・選択・GGUF の確認に失敗したらここで止まる
  eval "$CFG"
  GGUF=${GGUF:-$GGUF_PATH}
  echo "[serve] mode=${RUN_MODE} model_type=${MODEL_TYPE} model=${MODEL} quant=${QUANT} offload=${OFFLOAD} gguf=${GGUF}（見積もり VRAM ${EST_VRAM_GIB} GiB・RAM ${EST_RAM_GIB} GiB）" >&2
  # TE を GGUF にする組み合わせなら、text encoder も GGUF で読む（plugin の te_gguf.py。QWEN_TE_GGUF を直接指定していればそちらが優先）
  if [[ -n ${TE_GGUF_PATH:-} && -z ${QWEN_TE_GGUF:-} ]]; then
    export QWEN_TE_GGUF=$TE_GGUF_PATH
  fi
  [[ -n ${QWEN_TE_GGUF:-} ]] && echo "[serve] text_encoder=${QWEN_TE_GGUF}" >&2
  # MiniMax-H3-Image の TE の残層（説明文・翻訳に使う。#153）。autoconfig.py が予算に収まる組だけ選ぶ。
  # 読まないときも空で渡し、プラグインが別のリビジョンの残層を探しにいかないようにする（QWEN_TE_TAIL_GGUF の直接指定が優先）
  if [[ $MODEL_TYPE == minimax && -z ${QWEN_TE_TAIL_GGUF+x} ]]; then
    if [[ -n ${TE_TAIL_FILE:-} && -z ${TE_TAIL_PATH:-} ]]; then
      echo "[serve] TE の残層（${TE_TAIL_FILE}）がキャッシュにありません。scripts/download.sh で取得するまで、説明文・翻訳は使えません" >&2
    fi
    export QWEN_TE_TAIL_GGUF=${TE_TAIL_PATH:-}
  fi
  [[ -n ${QWEN_TE_TAIL_GGUF:-} ]] && echo "[serve] text_encoder_tail=${QWEN_TE_TAIL_GGUF}" >&2
  # MiniMax-H3（動画）は TE の残層を読まない（説明文・翻訳は使わない）。空で渡し、プラグインが探しにいかないようにする
  [[ $MODEL_TYPE == minimax-video ]] && export QWEN_TE_TAIL_GGUF=
  # 説明文・翻訳が使えるか（server.json に残し、アプリが表示を切り替える）
  TEXT_GEN=$DESCRIBE
  [[ $MODEL_TYPE == minimax ]] && TEXT_GEN=$([[ -n ${QWEN_TE_TAIL_GGUF:-} ]] && echo 1 || echo 0)
fi

# リポジトリ名を渡すと BF16 の DiT（約 14GB）まで取りにいくので、キャッシュ内のファイルを並べたディレクトリを渡す。
# QWEN_TRANSFORMER_DIR のときは DiT だけを差し替える（text encoder・VAE・scheduler は GGUF のときと同じにして、DiT の差だけを比べる）。
# 公式の Turbo 版のパイプラインは scheduler の設定が違うので、そのままは使わない
BASE=$(.venv/bin/python -c 'import sys; sys.path.insert(0, "scripts"); import autoconfig as a; print(a.pipeline_dir(sys.argv[1], sys.argv[2] or None))' "$MODEL" "${QWEN_TRANSFORMER_DIR:-}")
echo "[serve] pipeline=${BASE}" >&2

if [[ -n ${QWEN_TRANSFORMER_DIR:-} ]]; then
  ARGS=(--host "$HOST" --port "$PORT" --vae-use-tiling --max-num-seqs 1)
else
  ARGS=(--host "$HOST" --port "$PORT"
    --diffusion-quantization-config "{\"method\":\"gguf\",\"gguf_model\":\"${GGUF}\"}"
    --max-num-seqs 1)
  # VAE のタイル分割は Qwen-Image-2.1 の指定（MiniMax-H3-Image の VAE は自前でタイルに分けてデコードする）
  [[ $MODEL_TYPE == qwen ]] && ARGS+=(--vae-use-tiling)
fi
[[ -n "$OFFLOAD_CONFIG" ]] && ARGS+=(--diffusion-offload-config "$OFFLOAD_CONFIG")
# モデル種別ごとに足す引数（MiniMax-H3（動画）は --trust-remote-code。autoconfig.py の ModelType.serve_args）
if [[ -n ${SERVE_ARGS:-} ]]; then
  read -r -a TYPE_ARGS <<<"$SERVE_ARGS"
  ARGS+=("${TYPE_ARGS[@]}")
  echo "[serve] model_type_args=${SERVE_ARGS}" >&2
fi
# 動画のモデルはロードが長い（DiT・TE・動画の VAE で 30〜60 GB を読む）ので、起動待ちの上限を延ばす
if [[ ${OUTPUT:-image} == video ]]; then
  INIT_TIMEOUT=${ATELIER_INIT_TIMEOUT:-3600}
  ARGS+=(--init-timeout "$INIT_TIMEOUT" --stage-init-timeout "$INIT_TIMEOUT")
  # 長い動画で VRAM が足りずに落ちると、PyTorch の確保の断片化が残り、そのあとは短い動画でも落ち続けた（#160。RTX 4090 Laptop 16GB）。
  # expandable_segments にすると、落ちたあとも次の要求から元どおり動いた。利用者が指定していればそちらを使う
  export PYTORCH_CUDA_ALLOC_CONF=${PYTORCH_CUDA_ALLOC_CONF:-expandable_segments:True}
  echo "[serve] PYTORCH_CUDA_ALLOC_CONF=${PYTORCH_CUDA_ALLOC_CONF}" >&2
fi
# text と参考画像の K/V（プレフィックスの KV キャッシュ。全層ぶんを VRAM に置く）の持ち方。
# auto=BF16、fp8_v=V だけ FP8、fp8=K と V を FP8。VRAM 16 GB・full-layer で収まる参考画像は auto 1 枚、fp8_v 2 枚、fp8 3 枚（2026-11-06）。
# 既定は fp8_v（BF16 との差は PSNR 43 dB 前後で、見た目は変わらない）
# Qwen-Image-2.1 の DiT の設定なので、MiniMax-H3-Image では付けない
if [[ $MODEL_TYPE == qwen ]]; then
  PREFIX_KV=${QWEN_PREFIX_KV:-fp8_v}
  [[ "$PREFIX_KV" != auto ]] && ARGS+=(--stage-overrides "{\"0\":{\"extras\":{\"prefix_kv_cache_dtype\":\"${PREFIX_KV}\"}}}")
  echo "[serve] prefix_kv=${PREFIX_KV}" >&2
fi
# vLLM に足す引数（空白区切り）。複数 GPU の並列化（doc/setup.md「GPU が複数あるとき」）などに使う。
# 例: QWEN_SERVE_ARGS="--usp 2"。使う GPU は CUDA_VISIBLE_DEVICES で選ぶ
if [[ -n ${QWEN_SERVE_ARGS:-} ]]; then
  read -r -a EXTRA_ARGS <<<"$QWEN_SERVE_ARGS"
  ARGS+=("${EXTRA_ARGS[@]}")
  echo "[serve] extra=${QWEN_SERVE_ARGS}" >&2
fi
# 起動したサーバーの構成を logs/server.json に残す（Web アプリの Backend が状態の表示とモデルの判定に使う）。
# exec で vLLM に置き換わっても PID は変わらないので、$$ がサーバーの PID になる
mkdir -p logs
.venv/bin/python - "$$" "$PORT" "$MODEL" "$QUANT" "$OFFLOAD" "${GGUF:-$QWEN_TRANSFORMER_DIR}" "${TE_QUANT:-}" "${RUN_MODE:-}" "$MODEL_TYPE" "${CUDA_VISIBLE_DEVICES-}" "${TEXT_GEN:-1}" "${OUTPUT:-image}" <<'PY'
import json, sys, time
pid, port, model, quant, offload, weights, te_quant, mode, model_type, gpu, text_gen, output = sys.argv[1:13]
# gpu は CUDA_VISIBLE_DEVICES（nvidia-smi の番号）。指定が無ければ None（0 番から使う）
info = {"pid": int(pid), "port": int(port), "model_type": model_type, "model": model, "quant": quant, "offload": offload,
        "weights": weights, "te_quant": te_quant or None, "mode": mode or None, "gpu": gpu or None,
        # 説明文・翻訳（TE に文章を生成させる）が使えるか。MiniMax-H3-Image は TE の残層を読んだときだけ（#153）
        "text_generation": text_gen == "1",
        # 作るもの（image / video。#160）
        "output": output,
        "started": time.strftime("%Y-%m-%d %H:%M:%S")}
json.dump(info, open("logs/server.json", "w"), ensure_ascii=False, indent=1)
PY
# 書いた構成は、vLLM 自身も GET /v1/atelier/server で返す（アプリを別の端末で動かすとき用。プラグインの server_info.py、#141）
export ATELIER_SERVER_INFO="$PWD/logs/server.json"
# 受け付けるモデル名は、モデル種別のベースモデルの名前（qwen は Qwen/Qwen-Image-2.1）
exec .venv/bin/vllm serve "$BASE" --omni --served-model-name "$BASE_REPO" "${ARGS[@]}"
