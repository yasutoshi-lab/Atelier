# 使い方

サーバー（OpenAI 互換 API）・対話 CLI・オフライン生成の 3 通りで画像を作れる。どれも、量子化とオフロード方式は
`scripts/autoconfig.py` が端末に合わせて自動で選ぶ（→[仕組み](how-it-works.md)）。

## サーバー（OpenAI 互換 API）

`scripts/serve.sh [ポート]` で起動する（既定 8091）。起動時に、選ばれた量子化とオフロード方式を `[serve] quant=... offload=...` と表示する。
`127.0.0.1` だけで待ち受け、認証はない。別のマシンから使うときは、ポートを外へ開けずに `ssh -L 8091:127.0.0.1:8091 <サーバー>` で転送する。
起動中は GPU のメモリを確保し続けるので、使い終わったら Ctrl-C で止める。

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

## 対話 CLI（cli.py）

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

`--size`・`--steps`・`--cfg-scale`・`--negative-prompt` は API のパラメータと同じ意味。`cli.py` 固有の引数は次のとおり。

| 引数 | 既定 | 内容 |
|---|---|---|
| `-n`, `--count` | 1 | 1 回の入力で作る枚数。1 枚ごとに別のシードを使う。`0` で Ctrl-C まで作り続ける |
| `--seed` | ランダム | 指定すると、その値から 1 枚ごとに +1 する |
| `--cfg-range` | なし | `2.0-6.0` のように範囲を指定すると、1 枚ごとに CFG をその範囲から一様乱数で選ぶ（小数 2 桁に丸める）。`--cfg-scale` より優先する |
| `-o`, `--output-dir` | `outputs/<日時>_cli/` | 既存のディレクトリなら、ファイルの連番を続きから振る |
| `--url` / `--timeout` | `http://127.0.0.1:8091` / 1800 秒 | 接続先と 1 リクエストの待ち時間 |

画像は `<連番>_seed<シード>.png` で保存し、プロンプト・シード・条件・所要時間を同じ場所の `history.jsonl` に 1 行ずつ足していく。
気に入った 1 枚は、そのシードを `--seed` に渡せば作り直せる。
`--cfg-range` を付けたときはファイル名が `<連番>_seed<シード>_cfg<値>.png` になり、その 1 枚の CFG も `history.jsonl` に残る。
作り直すときは、そのシードとあわせて CFG の値を `--cfg-scale` に渡す。

CFG はネガティブプロンプトを渡したときだけ効く（パイプラインが `true_cfg_scale > 1` かつネガティブプロンプトありのときだけ CFG を有効にする）。
避けたい要素が特に無くても、CFG の値を効かせたいときは `--negative-prompt " "` を付ける。

1 回だけ送って結果を保存する `scripts/request.py "<プロンプト>"` もある。引数は `--size`・`--steps`・`--cfg-scale`・
`--negative-prompt`・`--seed`・`--url` で、保存先は `outputs/<日時>_api/`。

## オフライン生成（generate.py）

サーバーを使わず、スクリプトの中で推論エンジンを直接起動して生成する。毎回モデルのロード（約 50 秒）が入るので、
まとまった枚数をファイルから作るときに向く。

```bash
.venv/bin/python scripts/generate.py --prompt "A ceramic teapot on a wooden table"
.venv/bin/python scripts/generate.py --prompt-file prompts/sample.txt --run-name sample   # 1 行 1 プロンプト
```

`--height` / `--width`（既定 1024）・`--steps`（50）・`--cfg-scale`（4.0）・`--negative-prompt`・`--seed`（42。プロンプトごとに +1）・
`--num-images`（プロンプトごとの枚数）が使える。出力は `outputs/<日時>[_ラベル]/` に `<プロンプト番号>_<枚番号>_seed<シード>.png` と、
量子化・オフロード方式・条件・所要時間・各ライブラリのバージョンを記録した `run.json`。

量子化とオフロード方式を固定したいときは `--quant`（`BF16` / `Q8_0` / `Q6_K` / `Q5_K_M` / `Q4_K_M` / `Q4_0`）と
`--offload`（`none` / `te-layer` / `full-layer`）を渡す。`serve.sh` と `download.sh` では、同じ指定を環境変数 `QWEN_QUANT`・`QWEN_OFFLOAD` で行う。
固定した量子化は、先に `QWEN_QUANT=<量子化> scripts/download.sh` で取得しておく。
