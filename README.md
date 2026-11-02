# Qwen-Image-2.1 GGUF on vLLM-Omni（VRAM 16 GB）

画像生成モデル Qwen-Image-2.1 を、VRAM 16 GB の GPU 1 枚で vLLM-Omni 0.32.0 に載せて動かすための環境一式。8 ビット量子化版の
`abenzerps/Qwen-Image-2.1-Uncensored-Quantized`（Q8_0 GGUF）を使い、OpenAI 互換 API・対話 CLI・バッチ生成のスクリプトを含む。
vLLM-Omni は、LLM 推論エンジン vLLM で画像生成などのモデルを動かすためのプロジェクトで、GGUF は量子化した重みを収めるファイル形式。

vLLM-Omni 0.32.0 は Qwen-Image-2.1 の GGUF にも、16 GB の GPU で必要になるオフロードにも対応していない。
そのまま起動すると、テキストを数値表現に変える部品（text encoder、BF16 で 17.5 GB）を GPU に載せた時点でメモリが尽きて止まる。
このリポジトリは `plugin/` の小さなパッチでそこを補い、text encoder を 1 層ずつ GPU へ送る構成にした。
RTX 4090 Laptop（16 GB）では 1024×1024・50 ステップの 1 枚が 83〜123 秒、VRAM のピークは 14,077 MiB だった。

モデルのライセンスは Qwen Research License で、商用利用には制限がある。また、使う GGUF 版は安全チェッカーと
コンテンツフィルタを外した版で、プロンプトどおりに何でも生成する。どちらも使い始める前に
[ライセンスと生成物の扱い](#ライセンスと生成物の扱い)を読んでほしい。

導入は「動作要件」から「クイックスタート」まで読めば足りる。それより後ろは、必要になったときに引く参照用。

## 動作要件

| 項目 | 要件 |
|---|---|
| OS | Linux（x86_64 または aarch64、glibc 2.28 以上）。Jetson は対象外 |
| GPU | NVIDIA、compute capability 8.0 以上（Ampere 以降。BF16 を使うため）、VRAM 16 GB 以上 |
| ドライバ | 対応 CUDA が 12.0 以上（`nvidia-smi` の `CUDA Version`）。13.0 以上（ドライバ 580 以上）を推奨 |
| RAM | text encoder の約 15 GB を CPU メモリに置くため、32 GB 以上を目安とする（推定。ピークは未計測） |
| ディスク | モデル約 25 GB（GGUF 7.1 GB＋ベースモデル 18 GB）と `.venv` 約 9 GB |
| ツール | [uv](https://docs.astral.sh/uv/)、bash、curl |

HuggingFace のトークンは要らない（2 つのモデルリポジトリはどちらもアクセス制限なし。2026-11-02 確認）。

動作を確かめたのは次の 1 台だけ。

| 項目 | 値 |
|---|---|
| GPU / RAM | RTX 4090 Laptop 16 GB（compute capability 8.9）/ 62 GB |
| ドライバ / CUDA | 580.95.05 / 13.0 |
| OS / Python | Ubuntu 24.04 / 3.12 |
| vLLM / vLLM-Omni / vllm-gguf-plugin | 0.32.0 / 0.32.0 / 0.0.5 |
| PyTorch | 2.13.0+cu130 |

## クイックスタート

```bash
git clone <このリポジトリ> Qwen-Image-2.1-Verification && cd Qwen-Image-2.1-Verification
scripts/setup.sh        # .venv を作る。GPU のドライバに合う vLLM・PyTorch を選んで入れる
scripts/download.sh     # 約 25 GB を HF キャッシュへ取得し、GGUF の SHA256 を照合する
scripts/serve.sh 8091   # サーバーを起動（ロードに約 50 秒）。止めるときは Ctrl-C
```

別のターミナルで画像を作る。

```bash
.venv/bin/python scripts/cli.py "A ceramic teapot on a wooden table" -n 2
# -> outputs/<日時>_cli/001_seed<シード>.png, 002_seed<シード>.png
```

サーバーを立てずに 1 回だけ生成するなら、`generate.py` でもよい（→[オフライン生成](#オフライン生成generatepy)）。

## 使い方

### サーバー（OpenAI 互換 API）

`scripts/serve.sh [ポート]` で起動する（既定 8091）。`127.0.0.1` だけで待ち受け、認証はない。
別のマシンから使うときは、ポートを外へ開けずに `ssh -L 8091:127.0.0.1:8091 <サーバー>` で転送する。
起動中は GPU を約 14 GB 使い続けるので、使い終わったら止める。

```bash
curl -s http://127.0.0.1:8091/health      # 200 が返れば、リクエストを受け付けられる
curl -s http://127.0.0.1:8091/v1/models   # モデル名は Qwen/Qwen-Image-2.1
```

画像生成は `POST /v1/images/generations` に送る。OpenAI の Images API と同じ形で、`seed` などは独自の追加パラメータになる。

```bash
curl -s http://127.0.0.1:8091/v1/images/generations \
  -H "Content-Type: application/json" \
  -d '{
    "model": "Qwen/Qwen-Image-2.1",
    "prompt": "A ceramic teapot on a wooden table, soft morning light",
    "size": "1024x1024",
    "seed": 42,
    "num_inference_steps": 50,
    "true_cfg_scale": 4.0,
    "negative_prompt": "blurry, low quality"
  }' | python3 -c 'import sys,json,base64; open("out.png","wb").write(base64.b64decode(json.load(sys.stdin)["data"][0]["b64_json"]))'
```

OpenAI Python SDK からは、独自パラメータを `extra_body` に入れて渡す。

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

| パラメータ | 内容 |
|---|---|
| `prompt` | 必須 |
| `size` | `"幅x高さ"`。幅・高さとも 32 の倍数 |
| `n` | 枚数（1〜10）。シードを 1 枚ずつ記録したいなら、`n=1` で繰り返し送る |
| `seed` | 乱数シード。同じ値と同じ条件なら、オフライン生成と同じ画像になる（512×512・20 ステップの 1 組で確認） |
| `num_inference_steps` | ステップ数。増やすと時間がほぼ比例して伸びる |
| `true_cfg_scale` | CFG（プロンプトへの従わせ方を強める仕組み）の強さ。1.0 で CFG を切ると速くなる |
| `negative_prompt` | 避けたい内容 |
| `response_format` | `b64_json` のみ。`url` は vLLM-Omni 0.32.0 では未実装 |

応答の `data[0].b64_json` が PNG（Base64）で、`metrics.peak_memory_mb` に GPU メモリのピークが入る。
サーバーはリクエストを 1 件ずつ順に処理する（`--max-num-seqs 1`）。

### 対話 CLI（cli.py）

サーバーに接続して、プロンプトを 1 行入れるたびに画像を保存する。出力先と生成条件は起動時に決める。

```bash
.venv/bin/python scripts/cli.py -o outputs/my-session --size 1024x1024 --seed 42
```

```
出力先: outputs/my-session
size=1024x1024 steps=50 cfg=4.0 seed=42 から +1 1 入力あたり=1 枚
プロンプトを入力して Enter。空 Enter で直前のプロンプトを再生成（終了: exit / Ctrl-D）

prompt> A ceramic teapot on a wooden table
  84.1s -> outputs/my-session/001_seed42.png
prompt> exit
1 枚保存しました: outputs/my-session
```

何も入れずに Enter を押すと、直前のプロンプトを新しいシードでもう一度作る。生成中に Ctrl-C を押すと、
そのプロンプトの生成を打ち切って入力待ちに戻る（サーバー側で作りかけの 1 枚は止まらない）。

プロンプトを引数で渡すと、対話せずに `-n` 枚作って終わる。シェルスクリプトから呼ぶとき向けで、1 枚も保存できなければ終了コード 1 を返す。
`$PROMPT` は必ずダブルクォートで囲む。

```bash
.venv/bin/python scripts/cli.py "$PROMPT" -n "$NUM"
.venv/bin/python scripts/cli.py "A ceramic teapot" -n 0     # Ctrl-C を押すまで作り続ける
```

`cli.py` 固有の引数は次のとおり。`--size`・`--steps`・`--cfg-scale`・`--negative-prompt` は API のパラメータと同じ意味。

| 引数 | 既定 | 内容 |
|---|---|---|
| `-n`, `--count` | 1 | 1 回の入力で作る枚数。1 枚ごとに別のシードを使う。`0` で Ctrl-C まで作り続ける |
| `--seed` | ランダム | 指定すると、その値から 1 枚ごとに +1 する |
| `-o`, `--output-dir` | `outputs/<日時>_cli/` | 既存のディレクトリなら、ファイルの連番を続きから振る |
| `--url` / `--timeout` | `http://127.0.0.1:8091` / 1800 秒 | 接続先と 1 リクエストの待ち時間 |

画像は `<連番>_seed<シード>.png` で保存し、プロンプト・シード・条件・所要時間を同じ場所の `history.jsonl` に 1 行ずつ足していく。
気に入った 1 枚は、そのシードを `--seed` に渡せば作り直せる。

1 回だけ送って結果を保存する `scripts/request.py "<プロンプト>"` もある。引数は `--size`・`--steps`・`--cfg-scale`・
`--negative-prompt`・`--seed`・`--url` で、保存先は `outputs/<日時>_api/`。

### オフライン生成（generate.py）

サーバーを使わず、スクリプトの中で推論エンジンを直接起動して生成する。毎回モデルのロード（約 50 秒）が入るので、
まとまった枚数をファイルから作るときに向く。

```bash
.venv/bin/python scripts/generate.py --prompt "A ceramic teapot on a wooden table"
.venv/bin/python scripts/generate.py --prompt-file prompts/sample.txt --run-name sample   # 1 行 1 プロンプト
```

`--height` / `--width`（既定 1024）・`--steps`（50）・`--cfg-scale`（4.0）・`--negative-prompt`・`--seed`（42。プロンプトごとに +1）・
`--num-images`（プロンプトごとの枚数）が使える。出力は `outputs/<日時>[_ラベル]/` に `<プロンプト番号>_<枚番号>_seed<シード>.png` と、
条件・所要時間・各ライブラリのバージョンを記録した `run.json`。

`--offload` は既定の `te-layer` から変えない。ほかの値（`model` / `layerwise` / `none`）は text encoder を丸ごと GPU に載せるので、
16 GB では足りないと見込んでいる。試したのは `model` だけで、それもパッチを入れる前の状態での結果。
`--gguf` で別の量子化を指定できるが、確かめたのは Q8_0 だけ。

## VRAM 16 GB に収める仕組み：text encoder だけを 1 層ずつ GPU へ送る

Qwen-Image-2.1 は 3 つの部品でできている。プロンプトを数値表現に変える text encoder（Qwen3-VL 8B）、
その表現を手がかりにノイズから画像を作り出す本体（DiT。Diffusion Transformer の略）、できた結果を画像に戻す VAE だ。
GGUF に入っているのは DiT だけで、残りはベースモデル `Qwen/Qwen-Image-2.1` から読む。

| 部品 | 取得元 | サイズ | 置き場所 |
|---|---|---:|---|
| DiT | `abenzerps/Qwen-Image-2.1-Uncensored-Quantized` の `qwen-image-2.1-UC-Q8_0.gguf` | 7.6 GB | GPU に常駐 |
| text encoder | `Qwen/Qwen-Image-2.1` の `text_encoder/` | 17.5 GB | 層以外の約 2.8 GB は GPU、言語モデル 36 層（13.9 GB）と画像エンコーダ 27 層（0.8 GB）は CPU |
| VAE | `Qwen/Qwen-Image-2.1` の `vae/` | 1.35 GB | GPU に常駐 |

ベースモデルの BF16 版 DiT（約 14 GB）は使わないので、`download.sh` は取得しない。

text encoder は単体で 16 GB を超える。最初は vLLM-Omni 標準の、部品を丸ごと入れ替えるオフロード（使わない部品を CPU メモリに退避する仕組み）を
試したが、初期化の途中で GPU の 15.5 GB を使い切って止まった。仮に初期化を通しても、text encoder を載せる番が来た時点で収まらない。
そこで text encoder の層を CPU メモリに置き、推論のたびに 1 層ずつ GPU へ転送する。
text encoder が動くのは 1 枚につき 1 回なので、転送のぶん遅くなるのはその 1 回だけだ。

vLLM-Omni 0.32.0 はこの構成を受け付けないので、`plugin/qwen21_gguf_patch` が 3 点を補う。site-packages は書き換えず、
`vllm.general_plugins` のエントリポイントとして全プロセスで読み込ませている。

- **初期化を CPU で行う。** 2.1 のパイプラインは、オフロードを指定しても text encoder と VAE を初期化の時点で GPU に載せるため、
  17.5 GB の text encoder でメモリ不足（OOM）になる。初代 Qwen-Image のパイプラインには同じ趣旨の修正（vLLM-Omni の
  [#7555](https://github.com/vllm-project/vllm-omni/issues/7555)）が入っているが、2.1 には無い
- **text encoder の層単位オフロードを宣言する。** 2.1 には、どの層を転送対象にするかの宣言（`OffloadPlan`）が無い
- **GGUF を text encoder に当てない。** vLLM-Omni は、事前量子化の形式を一覧（`PRE_QUANTIZED_METHODS`）で判別して text encoder から外すが、
  この一覧に `gguf` が無い。そのままだと BF16 の text encoder に GGUF 用の重みの枠が作られ、
  `Following weights were not initialized from checkpoint` で失敗する

vLLM-Omni を上げるときは、上流で直っていないか確かめてからこのパッチを外す。

### 実測

RTX 4090 Laptop 16 GB、2026-11-02。各条件 1 回の計測。

| 条件 | ロード | 1 枚あたり | VRAM ピーク |
|---|---:|---:|---:|
| 512×512・20 ステップ・CFG 4.0 | 54.5 秒 | 7.2 秒 | 未計測 |
| 1024×1024・50 ステップ・CFG 4.0 | 48.1 秒 | 83〜123 秒 | 14,077 MiB |

1024×1024 は `prompts/sample.txt` の 3 プロンプトを続けて作った値で、英語の 2 枚が 83 秒と 86 秒、日本語の 1 枚が 123 秒だった。
VRAM ピークは `nvidia-smi` を 0.5 秒間隔で記録した最大値で、ほかのプロセスの使用分も含む。

## setup.sh が選ぶビルド

vLLM と PyTorch は CUDA のバージョンごとに別のビルドが配布されている。`setup.sh` はドライバが対応する CUDA のバージョンを読み、
合うビルドを `.venv` に入れる。端末に依存しないもの（vllm-omni・vllm-gguf-plugin・huggingface_hub・`plugin/`）は `requirements.txt` で固定している。

| ドライバの対応 CUDA | 選ぶビルド | vLLM 0.32.0 | PyTorch 2.13.0 |
|---|---|---|---|
| 13.0 以上（ドライバ 580 以上） | `cu130` | PyPI の標準版 | cu130 版 |
| 12.0〜12.9 | `cu129` | GitHub リリースの `+cu129` 版 | cu129 版 |
| 12.0 未満 | 中止 | 配布物なし | |

CUDA 12.0〜12.8 のドライバでは、警告を出したうえで `cu129` を入れる。CUDA 12 系のビルドは同じ 12 系の古いドライバでも動くという
互換の仕組み（マイナーバージョン互換）に頼るためで、動かなければドライバを 575 以上に上げる。
compute capability 8.0 未満の GPU・Jetson・glibc 2.28 未満・x86_64 と aarch64 以外の CPU では、入れる前に止める。

入れ終わると GPU で BF16 の行列積を 1 回流して確かめ、判別結果と入った版を `.venv/device-profile.json` に残す。
既存の `.venv` が別のビルドで作られていれば、自動で作り直す。

```bash
scripts/setup.sh --detect          # 判別結果だけ表示
scripts/setup.sh --dry-run         # 空の一時環境で依存を解決し、入る版を表示するだけ
scripts/setup.sh --variant cu129   # ビルドを手動で指定
scripts/setup.sh --recreate        # .venv を作り直す
```

実機で構築まで通したのは `cu130` だけで、`cu129` は `--dry-run` による依存解決までしか確かめていない。

## うまく動かないとき

- **起動中に `CUDA out of memory`** → VRAM が 16 GB 未満か、ほかのプロセスが GPU を使っている。`nvidia-smi` で空きを確かめる。
  `--offload` を `te-layer` 以外にしている場合も起きる
- **`Following weights were not initialized from checkpoint`** → `plugin/` が入っていない。`scripts/setup.sh` をもう一度流す
- **`LocalEntryNotFoundError`** → `scripts/download.sh` が終わっていない。ベースモデルは HuggingFace キャッシュに取得済みのファイルだけを使い、
  足りなくても自動では取りにいかない
- **`cli.py` が「サーバーに接続できません」で終わる** → `scripts/serve.sh` がまだロード中か、起動していない。`/health` が 200 になるまで待つ
- **`setup.sh` が「torch から GPU が見えません」で止まる** → ドライバとビルドの組み合わせが合っていない。`--detect` の結果を見て、
  必要なら `--variant` で指定し直す

`HF_HOME` や `HF_HUB_CACHE` でキャッシュの場所を変えるなら、`download.sh` と実行時の両方で同じ値にする。
後述の `run_job.sh` はこれらの変数を引き継がない。

## 長いジョブを systemd で動かす（任意）

GNOME などのデスクトップ環境では、メモリが逼迫すると systemd-oomd がデスクトップのセッションごとプロセスを止めることがある。
`scripts/run_job.sh` は、ジョブを `sudo systemd-run` でログインセッションの外に起動し、メモリ上限（`MemoryHigh=32G`・`MemoryMax=40G`）を付ける。
上限値は RAM 62 GB の環境に合わせた値なので、自分の環境に合わせて書き換える。sudo の権限が要る。

```bash
scripts/run_job.sh qwen-serve scripts/serve.sh 8091   # ログは logs/qwen-serve-<日時>.log
sudo systemctl stop qwen-serve                        # 止める
```

## ライセンスと生成物の扱い

このリポジトリにモデルの重みは含まれない。重みは `download.sh` が各配布元から取得するので、利用者は配布元の条件に従う。

- ベースモデル `Qwen/Qwen-Image-2.1` と GGUF 版 `abenzerps/Qwen-Image-2.1-Uncensored-Quantized` のライセンスは、
  どちらもモデルカード上 Qwen Research License（`license_name: qwen-research`、2026-11-02 確認）。商用で使えるかは条文を読み、
  必要なら専門家に相談する
- このリポジトリのコード（`scripts/`・`plugin/`）は [Apache License 2.0](LICENSE)

GGUF 版は、配布元の説明では安全チェッカーとコンテンツフィルタを外してある。生成物の責任は利用者が負う。
実在の人物や他者の著作物に関わる生成、住んでいる国・地域の法令に触れうる生成はしない。作った画像を共有・公開する前には中身を確かめる。
生成物を置く `outputs/` は git の追跡対象から外してある。

## 検証の範囲

- 確かめたのは、テキストからの画像生成（オフライン生成とサーバー経由。curl・OpenAI SDK・`request.py`・`cli.py`）。
  画像を入力に渡す生成（編集）は試していない
- Qwen-Image-2.1 は、vLLM-Omni 公式ドキュメントの GGUF 対応表にもオフロード対応表にも載っていない。動いているのは上記のパッチを当てた状態
- 同じ GGUF リポジトリの NVFP4 版（`qwen-image-2.1-UC-NVFP4.safetensors`）は使えない。中身が ComfyUI 用の形式で、
  vLLM-Omni が読む NVIDIA ModelOpt 形式と違う。加えて vLLM-Omni の NVFP4 は Blackwell 世代（compute capability 10.0 以上）でしか
  検証されておらず、Ada 世代の RTX 4090 には FP4 の演算器が無い

## ディレクトリ構成

```
.
├── scripts/
│   ├── setup.sh        # .venv の構築（ドライバに合うビルドを選ぶ）
│   ├── download.sh     # HF キャッシュへの取得と SHA256 照合
│   ├── serve.sh        # OpenAI 互換サーバー
│   ├── cli.py          # 対話 CLI・非対話の連続生成
│   ├── request.py      # API へ 1 回だけ送るクライアント
│   ├── generate.py     # オフライン生成
│   └── run_job.sh      # systemd-run でメモリ上限を付けて起動（任意）
├── plugin/             # vLLM-Omni 0.32.0 向けパッチ（vllm.general_plugins）
├── prompts/sample.txt  # generate.py 用のプロンプト例（1 行 1 プロンプト）
├── requirements.txt    # 端末に依存しないパッケージ
├── outputs/            # 生成物（git 追跡外）
└── logs/               # run_job.sh のログ（git 追跡外）
```

`download.sh` は環境変数 `GGUF_FILE`、`serve.sh` は `GGUF` で GGUF ファイルを差し替えられる（Q8_0 以外は未検証）。

## 参考リンク

- GGUF 版のモデルカード（ファイル一覧・ライセンス）: https://huggingface.co/abenzerps/Qwen-Image-2.1-Uncensored-Quantized
- ベースモデル: https://huggingface.co/Qwen/Qwen-Image-2.1
- vLLM-Omni の Qwen-Image-2.1 レシピ（公式の動かし方）: https://github.com/vllm-project/vllm-omni/blob/main/recipes/Qwen/Qwen-Image-2.1.md
- vLLM-Omni の GGUF 対応表: https://github.com/vllm-project/vllm-omni/blob/main/docs/user_guide/quantization/gguf.md
- GGUF を vLLM で読むプラグイン: https://github.com/vllm-project/vllm-gguf-plugin
