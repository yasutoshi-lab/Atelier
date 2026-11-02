# Qwen-Image-2.1-Verification

`abenzerps/Qwen-Image-2.1-Uncensored-Quantized` の **Q8_0 GGUF** を vLLM（vLLM-Omni）で動かす検証環境。

GitHub には上げない。ローカルの git で履歴だけ管理する。

## 構成

transformer の重みだけを GGUF から読み、それ以外はベースモデルから読む。vLLM-Omni の GGUF 対応は
transformer 限定で、GGUF リポジトリに `model_index.json` が無いため、ベースモデルの指定が必要になる。

| 部品 | 取得元 | サイズ |
|---|---|---:|
| transformer（DiT） | `abenzerps/Qwen-Image-2.1-Uncensored-Quantized` / `qwen-image-2.1-UC-Q8_0.gguf` | 7.59 GB |
| text encoder（Qwen3-VL 8B, BF16） | `Qwen/Qwen-Image-2.1` / `text_encoder/` | 17.53 GB |
| VAE | `Qwen/Qwen-Image-2.1` / `vae/` | 1.35 GB |
| scheduler・processor・各 config | `Qwen/Qwen-Image-2.1` | 小 |

どちらも HuggingFace のデフォルトキャッシュ `~/.cache/huggingface/hub` に置く。
ベースの BF16 transformer（約 14 GB）は使わないので取得しない。

```
Qwen-Image-2.1-Verification/
├── README.md
├── requirements.txt      # バージョン固定
├── scripts/
│   ├── setup.sh          # .venv 作成と依存の導入
│   ├── download.sh       # HF キャッシュへの取得と SHA256 照合
│   ├── generate.py       # オフライン生成（Omni エンジン直呼び）
│   ├── serve.sh          # OpenAI 互換サーバー（/v1/images/generations）
│   ├── request.py        # サーバーへのリクエスト用クライアント
│   └── run_job.sh        # このホスト用の起動ラッパー（systemd-run + メモリ上限）
├── prompts/sample.txt    # 1 行 1 プロンプト
├── outputs/              # 生成物（git 追跡外）。実行ごとに <日時>[_ラベル]/ を作る
└── logs/                 # ジョブのログ（git 追跡外）
```

## 環境

| 項目 | 値 |
|---|---|
| GPU | RTX 4090 Laptop 16 GB（Ada, SM89） |
| RAM | 62 GB |
| Driver / CUDA | 580.95.05 / 13.0 |
| Python | 3.12（uv の .venv） |
| vLLM / vLLM-Omni | 0.32.0 / 0.32.0 |
| vllm-gguf-plugin | 0.0.5 |
| torch | 2.13.0+cu130 |

## セットアップ

```bash
scripts/setup.sh      # .venv を作って requirements.txt を入れる
scripts/download.sh   # 約 27 GB。GGUF は配布元の SHA256SUMS と照合する
```

`HF_HOME` / `HF_HUB_CACHE` を設定するとキャッシュ先が変わるので、設定しないこと。

## 使い方

### オフライン生成

```bash
# 1 枚
.venv/bin/python scripts/generate.py --prompt "A ceramic teapot on a wooden table"

# ファイルのプロンプトをまとめて（シードはプロンプトごとに +1）
.venv/bin/python scripts/generate.py --prompt-file prompts/sample.txt --run-name sample
```

主な引数:

| 引数 | 既定 | 内容 |
|---|---|---|
| `--height` / `--width` | 1024 | 32 の倍数 |
| `--steps` | 50 | ステップ数 |
| `--cfg-scale` | 4.0 | `true_cfg_scale`。1.0 で CFG なし（速くなる） |
| `--negative-prompt` | なし | |
| `--seed` | 42 | |
| `--num-images` | 1 | プロンプトごとの枚数 |
| `--offload` | `model` | `model` / `layerwise` / `none` |
| `--gguf` | Q8_0 | ローカルパス・`repo/file.gguf`・`repo:Q4_K_M` 形式 |

出力は `outputs/<YYYYmmdd-HHMMSS>[_ラベル]/` に PNG と `run.json`（プロンプト・シード・生成条件・所要時間・
バージョン）を保存する。

### サーバー

```bash
scripts/serve.sh 8091                                   # 起動
.venv/bin/python scripts/request.py "A ceramic teapot"  # 別ターミナルから
```

`127.0.0.1` だけで待ち受ける。結果は `outputs/<日時>_api/` に保存する。

### このホストで長く回すとき

```bash
scripts/run_job.sh qwen-gen .venv/bin/python scripts/generate.py --prompt-file prompts/sample.txt
journalctl -u qwen-gen -f        # または logs/qwen-gen-*.log
```

`sudo systemd-run` で user@ の外に出し、`MemoryHigh=32G` / `MemoryMax=40G` を付ける。
メモリ圧力で systemd-oomd が GNOME ごと kill するのを避けるため。

## VRAM 16 GB での設定

Q8_0 の transformer（7.6 GB）と BF16 の text encoder（17.5 GB）は同時に GPU に載らない。
そこで既定では次の設定にしている。

- `enable_cpu_offload`（モデル単位）: text encoder と DiT を交互に GPU へ載せる
- `enable_cuda_graph_decode=False`: CUDA Graph が有効だと DiT の重みが GPU に固定され、
  オフロードしても VRAM が空かない（vLLM-Omni の Qwen-Image-2.1 レシピの記載）
- `vae_use_tiling`: VAE デコードのピークを下げる

text encoder 1 回分の転送が毎リクエストかかるので、そのぶん遅い。

## 注意

- **ライセンス**: Qwen Research License（ベースモデル準拠）。商用利用の可否は法務に確認すること。
- **コンテンツフィルタなし**: 配布元の説明では安全チェッカーやフィルタを外した版。
  出力の扱い（保存・共有）に注意する。`outputs/` は git 追跡外にしている。
- **検証状況**: vLLM-Omni の GGUF 対応表に載っているのは Qwen-Image / 2512 / Edit 系で、
  Qwen-Image-2.1 の GGUF は対応表に無い。GGUF アダプタはクラス名が `QwenImage` で始まるモデルに
  一致するので読み込み経路には乗るが、テンソル名の対応は実際に動かして確かめる必要がある。
- **NVFP4 版は使えない**: 同じリポジトリの `qwen-image-2.1-UC-NVFP4.safetensors` は ComfyUI
  （comfy-kitchen）形式で、vLLM-Omni が読む ModelOpt 形式ではない。また vLLM-Omni の NVFP4 は
  Blackwell（SM100+）でしか検証されておらず、このホストの Ada（SM89）には FP4 演算器が無い。

## 参考（一次情報）

- モデルカード: https://huggingface.co/abenzerps/Qwen-Image-2.1-Uncensored-Quantized
- ベースモデル: https://huggingface.co/Qwen/Qwen-Image-2.1
- vLLM-Omni Qwen-Image-2.1 レシピ: https://github.com/vllm-project/vllm-omni/blob/main/recipes/Qwen/Qwen-Image-2.1.md
- vLLM-Omni GGUF: https://github.com/vllm-project/vllm-omni/blob/main/docs/user_guide/quantization/gguf.md
- vllm-gguf-plugin: https://github.com/vllm-project/vllm-gguf-plugin
