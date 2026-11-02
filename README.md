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
│   ├── request.py        # サーバーへのリクエスト用クライアント（1 回きり）
│   ├── cli.py            # 対話 CLI（1 プロンプト → 1 枚）
│   └── run_job.sh        # このホスト用の起動ラッパー（systemd-run + メモリ上限）
├── plugin/               # vLLM-Omni 0.32.0 向けパッチ（vllm.general_plugins）
├── prompts/sample.txt    # 1 行 1 プロンプト
├── outputs/              # 生成物（git 追跡外）。実行ごとに <日時>[_ラベル]/ を作る
└── logs/                 # ジョブのログ（git 追跡外）
```

## 環境

動作確認したのはこのホストのみ。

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
scripts/setup.sh      # 端末を判別して .venv を構築する
scripts/download.sh   # 約 27 GB。GGUF は配布元の SHA256SUMS と照合する
```

### 端末ごとの版の選び方（setup.sh）

vLLM・PyTorch など CUDA の版で中身が変わるものは、NVIDIA ドライバが対応する CUDA の版
（`nvidia-smi` の `CUDA Version`）から選んで入れる。端末に依存しないもの（vllm-omni・GGUF プラグイン・
`plugin/`・huggingface_hub）は `requirements.txt` で固定する。

| ドライバの対応 CUDA | 選ぶ版 | vLLM 0.32.0 | PyTorch 2.13.0 |
|---|---|---|---|
| 13.0 以上（ドライバ 580 以上） | `cu130` | PyPI の標準版 | cu130 ビルド |
| 12.0〜12.9 | `cu129` | GitHub リリースの `+cu129` 版 | cu129 ビルド |
| 12.0 未満 | 中止 | 配布物なし | |

- CUDA 12.0〜12.8 のドライバでは、CUDA のマイナーバージョン互換で `cu129` を動かす（警告を出す）。
  動かない場合はドライバを 575 以上に更新する
- PyTorch 系は uv の `--torch-backend` で、選んだ版の PyTorch インデックスから取る
- 次の端末では中止する: compute capability 8.0 未満の GPU（BF16 が必要）、Jetson（L4T）、glibc 2.28 未満、
  x86_64・aarch64 以外
- 構築後に GPU で BF16 の行列積を 1 回流して確かめ、判別結果と入った版を `.venv/device-profile.json` に記録する
- 既存の `.venv` が別の版で作られていれば、自動で作り直す（同じ版なら差分だけ入れる）

```bash
scripts/setup.sh --detect          # 判別結果だけ表示
scripts/setup.sh --dry-run         # 空の一時 venv で依存解決だけ行い、入る版を表示
scripts/setup.sh --variant cu129   # 版を手動で指定
scripts/setup.sh --recreate        # .venv を作り直す
```

端末ごとの判別と配布物の対応は確認したが、実機で構築まで通したのはこのホスト（cu130）だけ。
cu129 は依存解決（`--dry-run`）までしか確かめていない。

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
| `--offload` | `te-layer` | `te-layer` / `model` / `layerwise` / `none`（16 GB では te-layer 以外は OOM） |
| `--gguf` | Q8_0 | ローカルパス・`repo/file.gguf`・`repo:Q4_K_M` 形式 |

出力は `outputs/<YYYYmmdd-HHMMSS>[_ラベル]/` に PNG と `run.json`（プロンプト・シード・生成条件・所要時間・
バージョン）を保存する。

### サーバー（OpenAI 互換 API）

```bash
scripts/run_job.sh qwen-serve scripts/serve.sh 8091   # 起動（約 1 分でロード完了）
curl -s http://127.0.0.1:8091/health                  # 200 が返れば受付可
sudo systemctl stop qwen-serve                        # 停止（GPU を約 13 GB 使い続けるので、使い終わったら止める）
```

`127.0.0.1:8091` だけで待ち受ける。エンドポイントは `POST /v1/images/generations`。
モデル名は `Qwen/Qwen-Image-2.1`（`GET /v1/models` で確認できる）。

**curl**

```bash
curl -s http://127.0.0.1:8091/v1/images/generations \
  -H "Content-Type: application/json" \
  -d '{
    "model": "Qwen/Qwen-Image-2.1",
    "prompt": "A ceramic teapot on a wooden table, soft morning light",
    "size": "1024x1024",
    "n": 1,
    "seed": 42,
    "num_inference_steps": 50,
    "true_cfg_scale": 4.0,
    "negative_prompt": "blurry, low quality",
    "response_format": "b64_json"
  }' | python3 -c 'import sys,json,base64; open("out.png","wb").write(base64.b64decode(json.load(sys.stdin)["data"][0]["b64_json"]))'
```

**OpenAI Python SDK**（OpenAI 標準に無いパラメータは `extra_body` で渡す）

```python
import base64
from openai import OpenAI

client = OpenAI(base_url="http://127.0.0.1:8091/v1", api_key="EMPTY")
r = client.images.generate(
    model="Qwen/Qwen-Image-2.1",
    prompt="A ceramic teapot on a wooden table, soft morning light",
    size="1024x1024",
    response_format="b64_json",
    extra_body={"seed": 42, "num_inference_steps": 50, "true_cfg_scale": 4.0,
                "negative_prompt": "blurry, low quality"},
)
open("out.png", "wb").write(base64.b64decode(r.data[0].b64_json))
```

**対話 CLI**（1 行入力するたびに画像を保存する）

```bash
.venv/bin/python scripts/cli.py -o outputs/my-session --size 1024x1024 --steps 50 --seed 42
```

```
出力先: outputs/my-session
size=1024x1024 steps=50 cfg=4.0 seed=42 から +1
プロンプトを入力して Enter（終了: exit / Ctrl-D）

prompt> A ceramic teapot on a wooden table
  84.1s -> outputs/my-session/001_seed42.png
prompt> exit
```

| 引数 | 既定 | 内容 |
|---|---|---|
| `-o`, `--output-dir` | `outputs/<日時>_cli/` | 保存先。既存のディレクトリなら番号を続きから振る |
| `--size` | `1024x1024` | 幅x高さ（32 の倍数） |
| `--steps` | 50 | ステップ数 |
| `--cfg-scale` | 4.0 | 1.0 で CFG なし（速い） |
| `--negative-prompt` | なし | |
| `--seed` | ランダム | 指定すると 1 枚ごとに +1 |
| `-n`, `--count` | 1 | 1 回の入力で生成する枚数（1 枚ごとに別シード）。`0` で Ctrl-C を押すまで生成し続ける |
| `--url` | `http://127.0.0.1:8091` | サーバー |

ファイル名は `<連番>_seed<シード>.png`。各生成の条件は保存先の `history.jsonl` に 1 行ずつ追記する。
何も入力せずに Enter を押すと、直前のプロンプトを新しいシードでもう一度生成する。↑↓ で入力履歴をたどれる。
生成中に Ctrl-C を押すと、そのプロンプトの生成を打ち切って入力待ちに戻る（サーバー側で生成中の 1 枚は止まらない）。
サーバーが起動していなければ、起動方法を表示して終了する。

同じプロンプトでランダムシードの画像を続けて作る例:

```bash
.venv/bin/python scripts/cli.py -n 4      # 1 回の入力で 4 枚（それぞれ別のランダムシード）
.venv/bin/python scripts/cli.py -n 0      # Ctrl-C を押すまで生成し続ける
```

プロンプトを引数で渡すと、対話せずに `-n` 枚生成して終了する（スクリプトからの呼び出し向け）。
1 枚も保存できなかったときは終了コード 1 を返す。

```bash
.venv/bin/python scripts/cli.py "$PROMPT" -n "$NUM"
.venv/bin/python scripts/cli.py "A ceramic teapot" -n 4 -o outputs/teapot --size 1024x1024 --steps 50
```

**同梱クライアント**（`outputs/<日時>_api/` に PNG と条件を保存する）

```bash
.venv/bin/python scripts/request.py "A ceramic teapot" --size 1024x1024 --steps 50 --seed 42
```

主なパラメータ（vLLM-Omni 0.32.0 の `ImageGenerationRequest`）:

| パラメータ | 内容 |
|---|---|
| `prompt` | 必須 |
| `size` | `"幅x高さ"`。32 の倍数 |
| `n` | 枚数（1〜10） |
| `seed` | 乱数シード。同じ値ならオフライン生成と同じ画像になる |
| `num_inference_steps` | ステップ数 |
| `true_cfg_scale` | CFG の強さ。1.0 で CFG なし（速い） |
| `negative_prompt` | 避けたい内容 |
| `response_format` | `b64_json`（既定）。`url` は未実装 |
| `output_format` | `png` など |

応答の `data[0].b64_json` が画像（Base64）。`metrics.peak_memory_mb` に GPU メモリのピークが入る。
1 リクエストずつ順に処理する（`--max-num-seqs 1`）。

### このホストで長く回すとき

```bash
scripts/run_job.sh qwen-gen .venv/bin/python scripts/generate.py --prompt-file prompts/sample.txt
journalctl -u qwen-gen -f        # または logs/qwen-gen-*.log
```

`sudo systemd-run` で user@ の外に出し、`MemoryHigh=32G` / `MemoryMax=40G` を付ける。
メモリ圧力で systemd-oomd が GNOME ごと kill するのを避けるため。

## VRAM 16 GB での設定とパッチ

text encoder（Qwen3-VL 8B, BF16）は単体で 17.5 GB あり、16 GB の GPU に載らない。
モデル単位のオフロード（text encoder と DiT を交互に GPU へ載せる方式）でも収まらないので、
**text encoder だけを層単位で CPU から GPU へ流し、DiT は GPU に常駐させる**構成にしている（`--offload te-layer`、既定）。

| GPU に常駐 | サイズ |
|---|---:|
| DiT（Q8_0 GGUF） | 7.6 GB |
| VAE | 1.35 GB |
| text encoder の層以外（埋め込み・LM head など） | 約 2.8 GB |

text encoder の言語モデル 36 層（13.9 GB）と視覚 27 層（0.8 GB）はピン留めした CPU メモリに置き、
推論時に 1 層ずつ GPU へ転送する。

vLLM-Omni 0.32.0 のままではこの構成で動かないので、`plugin/qwen21_gguf_patch` で 3 点を補っている。
site-packages は書き換えず、`vllm.general_plugins` のエントリポイントとして全プロセスで読み込む。

1. `gguf` を事前量子化形式（`PRE_QUANTIZED_METHODS`）に登録する。未登録だと GGUF の設定が
   text encoder にも当たり、「Following weights were not initialized from checkpoint」で失敗する
2. オフロード時は text encoder と VAE を CPU 上で初期化する。2.1 のパイプラインはオフロード指定に関係なく
   `.to(self.device)` で GPU に載せるため、ロード中に OOM になる（初代 Qwen-Image には同じ趣旨の修正 #7555 がある）
3. text encoder の層単位オフロード用の `OffloadPlan` を宣言する（2.1 には宣言が無い）

vLLM-Omni を更新するときは、上流で直っていないか確認してからこのパッチを外すこと。

## 実測（2026-11-02・このホスト）

| 条件 | ロード | 1 枚あたり | VRAM ピーク |
|---|---:|---:|---:|
| 512×512・20 ステップ・CFG 4.0 | 54.5 秒 | 7.2 秒 | — |
| 1024×1024・50 ステップ・CFG 4.0 | 48.1 秒 | 83〜123 秒 | 14,077 MiB |

VRAM ピークは `nvidia-smi` を 0.5 秒間隔で記録した値（他プロセスの使用分を含む）。1 回ずつしか測っていない。

## 注意

- **ライセンス**: Qwen Research License（ベースモデル準拠）。商用利用の可否は法務に確認すること。
- **コンテンツフィルタなし**: 配布元の説明では安全チェッカーやフィルタを外した版。
  出力の扱い（保存・共有）に注意する。`outputs/` は git 追跡外にしている。
- **検証状況**: vLLM-Omni の GGUF 対応表・オフロード対応表のどちらにも Qwen-Image-2.1 は載っていない。
  上記のパッチを当てたうえで、テキストからの画像生成（T2I）が動くことを確かめている。
  オフライン生成とサーバー経由（curl・OpenAI SDK・`request.py`）は確認済み。画像を条件にした生成（編集）は未確認。
- **NVFP4 版は使えない**: 同じリポジトリの `qwen-image-2.1-UC-NVFP4.safetensors` は ComfyUI
  （comfy-kitchen）形式で、vLLM-Omni が読む ModelOpt 形式ではない。また vLLM-Omni の NVFP4 は
  Blackwell（SM100+）でしか検証されておらず、このホストの Ada（SM89）には FP4 演算器が無い。

## 参考（一次情報）

- モデルカード: https://huggingface.co/abenzerps/Qwen-Image-2.1-Uncensored-Quantized
- ベースモデル: https://huggingface.co/Qwen/Qwen-Image-2.1
- vLLM-Omni Qwen-Image-2.1 レシピ: https://github.com/vllm-project/vllm-omni/blob/main/recipes/Qwen/Qwen-Image-2.1.md
- vLLM-Omni GGUF: https://github.com/vllm-project/vllm-omni/blob/main/docs/user_guide/quantization/gguf.md
- vllm-gguf-plugin: https://github.com/vllm-project/vllm-gguf-plugin
