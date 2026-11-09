# 使い方

サーバー（OpenAI 互換 API）・対話 CLI・Web UI・オフライン生成の 4 通りで画像を作れる。CLI と Web UI はサーバーへリクエストを送る。どれも、量子化とオフロード方式は
既定で Q5_K_M・full-layer になる（参考画像を使う前提。収まらない端末では `scripts/autoconfig.py` が端末に合わせて選ぶ。→[仕組み](how-it-works.md)）。
text-to-image だけで速さを優先するなら `QWEN_QUANT=Q8_0 QWEN_OFFLOAD=te-layer` を付けて起動する。

モデル（DiT の GGUF）は既定で **Turbo 版**で、8 ステップ・CFG 1.0 で使う。CLI・Web UI・オフライン生成のステップ数と CFG の既定値も
これに合わせてある。UC 版（50 ステップ・CFG 4.0 向け）を使うときは、環境変数 `QWEN_MODEL=uc` を付けてサーバーを起動し、
CLI・オフライン生成には `--model uc` を付ける（Web UI では「モデル」で選ぶ）。Turbo 版を 50 ステップ・CFG 4.0 で使うと、
コントラストと彩度が強すぎる絵になる（[比較](turbo-compare.md)）。CFG 1.0 ではネガティブプロンプトは効かない。

## サーバー（OpenAI 互換 API）

`scripts/serve.sh [ポート]` で起動する（既定 8091）。起動時に、選ばれたモデル・量子化・オフロード方式を `[serve] model=... quant=... offload=...` と表示する。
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
    "num_inference_steps": 8,
    "true_cfg_scale": 1.0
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
    extra_body={"seed": 42, "num_inference_steps": 8, "true_cfg_scale": 1.0},  # UC 版なら 50・4.0 とネガティブプロンプト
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
size=1024x1024 steps=8 cfg=1.0 seed=42 から +1 1 入力あたり=1 枚
プロンプトを入力して Enter。空 Enter で直前のプロンプトを再生成（終了: exit / Ctrl-D）

prompt> A ceramic teapot on a wooden table
  13.0s -> outputs/my-session/001_seed42.png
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
| `--model` | `QWEN_MODEL`、無ければ `turbo` | サーバーで動かしているモデル（`turbo` / `uc`）。`--steps`・`--cfg-scale` の既定値をこれに合わせる（turbo は 8・1.0、uc は 50・4.0） |
| `-n`, `--count` | 1 | 1 回の入力で作る枚数。1 枚ごとに別のシードを使う。`0` で Ctrl-C まで作り続ける |
| `--image` | なし | 参考画像。複数回指定で最大 4 枚。下の「参考画像から生成する」を参照 |
| `--size` | 参考画像があれば `auto`、無ければ `1024x1024` | `auto` は、最後の参考画像の縦横比で面積を約 1024×1024 にする |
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

## Web UI（webui.py）

ブラウザからサーバーを起動・停止し、プロンプトと条件を入れて、生成した画像をその場で一覧できる。
UI はサーバーとは別のプロセスで、単独で起動する。生成は `cli.py` と同じく、サーバーへ `POST /v1/images/generations`
（参考画像があれば `POST /v1/images/edits`）を送るだけで、UI 側ではモデルを読み込まない。
生成した画像の編集は「編集」タブ（[生成した画像を編集する](#生成した画像を編集する編集タブ)）、画像の説明文は「画像の説明」タブを使う。

```bash
.venv/bin/python scripts/webui.py                  # 起動時に出る http://<この端末の IP>:7860 を開き、画面から vLLM サーバーを起動する
.venv/bin/python scripts/webui.py --start-server   # UI と同時にサーバーも起動する
```

メモリ上限を付けて起動するときは `scripts/run_job.sh` を使う（[導入とトラブル対処](setup.md#長いジョブを-systemd-で動かす任意)）。
UI から起動したサーバーも同じ上限の中で動く。ログは `logs/qwen-webui-<日時>.log` に出る。

```bash
scripts/run_job.sh qwen-webui .venv/bin/python scripts/webui.py --start-server
sudo systemctl stop qwen-webui   # UI を止める。UI が起動したサーバーも止まる（--keep-server を付けたときを除く）
```

UI は待ち受けポート（`--port`）を変えれば同時にいくつ起動してもよいが、サーバーを止められるのは、そのサーバーを起動した UI だけ。ほかの UI からは、
動いているサーバーへ生成を送ることはできるが、止めたり起動し直したりはできない。起動した UI が終了したあとに開いた UI は、
動いているサーバーを引き継ぐ（`--keep-server` で UI だけ止めたとき）。

### サーバーの起動・停止

画面は「生成」「履歴」「サーバー」の 3 つのタブに分かれている。サーバーの状態（🟢 など）は、どのタブでも画面上部に出る。

「サーバー」タブで、モデル・量子化とオフロード方式（どちらも `auto` なら `serve.sh` と同じく Q5_K_M・full-layer）を選んで「起動」を押す。
量子化の欄には、取得済み（HF キャッシュにある）で、この環境で起動できるものだけが出る。UI の起動後に取得した量子化は、画面を開き直すと選べる。
ロードには 35〜40 秒かかった（Q8_0・te-layer）。状態は 2 秒ごとに更新され、ログの末尾も「サーバー」タブに出る。

| 表示 | 状態 | できること |
|---|---|---|
| ⚪ 停止中 | サーバーが動いていない | 起動 |
| 🟡 起動中 | UI から起動し、ロード中 | 停止 |
| 🟢 稼働中 | UI から起動し、受け付けられる | 生成・停止・再起動 |
| 🔵 外部 | 端末の `serve.sh` など、UI の外で起動したサーバーが動いている（ロード中も含む） | 生成のみ。UI からは止めない |
| 🔴 終了 | UI から起動したサーバーが落ちた | ログで原因を見て、起動し直す |

- サーバーは `scripts/serve.sh` を別のプロセスグループで起動したもので、ログは `logs/serve-<日時>.log` に出る。
  停止は、グループ全体に SIGTERM を送り、30 秒たっても残っていれば SIGKILL を送る
- UI の外で vLLM が動いている間は起動できない。2 つを同時にロードすると、GPU メモリが足りなくなり、RAM も OOM killer に止められて両方落ちた
- UI を Ctrl-C（または SIGTERM）で終了すると、UI から起動したサーバーも止める。`--keep-server` を付けると止めずに残し、
  次に UI を起動したときに引き継ぐ（PID を `logs/serve-managed.json` に残している）
- `serve.sh` に渡したい環境変数（`GGUF` など）は、UI の起動時に付ければそのまま渡る。`GGUF` にパスを指定すると、画面の量子化の選択より優先される

### 画像の生成

「生成」タブには、プロンプト・参考画像・ネガティブプロンプトの入力欄と「生成」「中止」ボタン、生成画像のギャラリーがある。
サイズ・幅・高さ・ステップ数・CFG・シード・枚数は、左のサイドバー（生成のオプション）にまとめてある。サイドバーは最初は閉じているので、画面左端のボタンで開く。

「生成」を押すと、右のギャラリーに 1 枚ずつ足されていく。各画像の下にシードが出る。
複数枚は `n=1` のリクエストを 1 枚ずつ送るので、全部そろう前から見られる。状態表示には何枚目か・1 枚ごとの所要時間・エラーが出る。

| 項目 | 既定 | 内容 |
|---|---|---|
| プロンプト | なし | 必須 |
| 参考画像 | なし | 1 枚ずつ追加する（最大 4 枚）。入れると、参考画像とプロンプトから生成する。すべて外すと text-to-image に戻る。iPhone の HEIC も使える（下の「参考画像の形式」）。下の「参考画像の順番」を参照 |
| ネガティブプロンプト | 空 | 空なら送らない。CFG を効かせたいだけなら空白 1 文字を入れる（下記） |
| サイズ | 1024x1024 | プリセットから選ぶか、幅・高さを直接入れる（32 の倍数）。「参考画像に合わせる（auto）」は、最後の参考画像の縦横比で面積を約 1024×1024 にする。参考画像を入れると自動でこれに切り替わり、外すと 1024x1024 に戻る（カスタムのときは変えない） |
| ステップ数 | 8（UC 版は 50） | 1〜100。「モデル」を切り替えると、そのモデルの推奨値になる |
| CFG | 1.0（UC 版は 4.0） | `true_cfg_scale`。1.0 で CFG なし（ネガティブプロンプトは効かない）。「モデル」を切り替えると、そのモデルの推奨値になる |
| シード | 空（ランダム） | 入れると、その値から 1 枚ごとに +1 する（`cli.py` と同じ規則）。押すたびにこの値から数え直す |
| 枚数 | 1 | 1〜100。状態表示には直近 10 枚の結果だけを出す（全部は保存先の `history.jsonl` にある） |

画像は `outputs/<日時>_webui/` に `<連番>_seed<シード>.png` で保存し、条件を同じ場所の `history.jsonl` に足していく（`cli.py` と同じ形式）。
保存先は UI を起動するたびに新しく作る。同じシード・同じ条件なら `cli.py` と同じ画像になる（512×512・20 ステップで確認）。
ただし、サーバーを起動して最初の 1 枚だけは、2 枚目以降と画素がわずかに違うことがあった（同じ条件の 2 回目からは一致）。

「中止」を押すと UI 側の待ちは打ち切るが、サーバー側で作りかけの 1 枚は止まらない。その 1 枚はできあがると保存先に保存される
（ギャラリーには出ない）。サーバーは 1 件ずつ処理するので、それが終わるまで次の生成は始まらない。
UI 側も同時に 1 件しか実行しないので、複数のタブから押すと順番待ちになる。

サーバーにつながらない・タイムアウトした・サーバーがエラーを返した、といった場合は状態表示に理由を出して止まり、UI は動き続ける。

| 引数 | 既定 | 内容 |
|---|---|---|
| `--host` / `--port` | `0.0.0.0` / 7860 | UI の待ち受け先。既定では同じネットワークの別ホストから開ける。この端末の中だけなら `--host 127.0.0.1` |
| `--url` / `--timeout` | `http://127.0.0.1:8091` / 1800 秒 | 接続先のサーバーと 1 リクエストの待ち時間。起動するサーバーのポートも `--url` から取る。この端末以外の URL では起動・停止できない |
| `-o`, `--output-dir` | `outputs/<日時>_webui/` | 既存のディレクトリなら、ファイルの連番を続きから振る |
| `--start-server` | なし | UI の起動と同時にサーバーも起動する |
| `--model` | `QWEN_MODEL`、無ければ `turbo` | 画面のモデルの初期値。ステップ数・CFG の初期値もこれに合わせる（`--start-server` でもこの値で起動する） |
| `--quant` / `--offload` | `auto` / `auto` | 画面の量子化・オフロード方式の初期値（`--start-server` でもこの値で起動する） |
| `--keep-server` | なし | UI を終了しても、UI から起動したサーバーを止めない |
| `--auth-file` | なし | 「ユーザー名:パスワード」を 1 行書いたファイル。指定すると UI にログインを求める |
| `--no-history` | なし | 「履歴」タブ（`outputs/` の過去の画像の閲覧）を出さない |

### 参考画像の順番

参考画像は「参考画像を追加」に 1 枚ずつ入れる。入れた画像は下の一覧に追加した順で並び、この順番のままサーバーへ渡す。
プロンプトでは、一覧の番号の横に出る呼び方（`1: the first image`、`2: the second image`…）で指す
（[書き方](#参考画像から生成する)）。

- 一覧の画像をクリックして選び、「◀ 前へ」「後へ ▶」で並べ替える。「選んだ画像を外す」で 1 枚、「すべて外す」で全部外す
- 4 枚入れると追加の欄は使えなくなる。1 枚外すと戻る
- サイズが「参考画像に合わせる（auto）」のときは、最後の 1 枚の縦横比で出力サイズが決まる。その画像には「※auto の縦横比はこの画像」と出る。
  並べ替えると幅・高さも計算し直す
- 生成を始めると、状態表示に渡す順（`1: person.png、2: outfit.png`）が出る。`history.jsonl` の `images` も同じ順で残る

### 過去の画像を見る（履歴タブ）

「履歴」タブでは、`outputs/` の下で画像を置いているディレクトリを新しい順に選び、画像を一覧できる
（`*_webui`・`*_cli` のほか、検証用のディレクトリも出る。参考画像のコピー置き場の `refs/` は出さない）。

- 1 ページ 24 枚。画像は縮小せずに送るので、LAN 越しだと 1 ページの表示に少し時間がかかる
- 画像を選ぶと、`history.jsonl` に残っている条件（プロンプト・ネガティブプロンプト・シード・サイズ・ステップ数・CFG・所要時間）と、
  参考画像（渡した順）が出る。`history.jsonl` が無いディレクトリでは、ファイル名だけ出る
- 「この条件を生成フォームに読み込む」で、条件を「生成」タブへ入れる。シードも同じ値が入るので、サーバーの量子化などが同じなら、そのまま押せば同じ画像を作り直せる。
  参考画像は保存先の `refs/` のコピーから戻す（一覧にはコピーのファイル名が出る）。サイズは記録した値のまま「カスタム」になる
- 読み取り専用で、UI からは消せない。見せるのは `outputs/` の下だけで、`..` やシンボリックリンクで外を指すものは出さない
- 画面を開いたあとに増えたディレクトリや画像は「一覧を更新」で出る
- 使わないときは `--no-history` を付ける。タブが消え、`outputs/` の画像も配信しなくなる

### 別のマシン（同じ LAN）から使う

UI は既定で `0.0.0.0` で待ち受けるので、同じ LAN の PC のブラウザから開ける。起動時に開く URL が出る
（有線と無線の両方がつながっていれば両方出る。どちらから開いてもよい）。

```
UI（LAN から）: http://192.168.x.x:7860
警告: LAN に公開中で、認証はありません。同じネットワークの誰でも生成とサーバーの起動・停止ができます（…）
```

- **既定では認証がない。** 同じネットワークの誰でも、生成と vLLM サーバーの起動・停止ができ、「履歴」タブで `outputs/` の画像も見られる。
  社内 LAN など、ほかの人もいるネットワークでは `--auth-file` を付ける。パスワードは引数や環境変数ではなくファイルで渡す
  （引数は `ps`、`run_job.sh` 経由の環境変数は `systemctl show` からほかのユーザーにも見えるため）

  ```bash
  (umask 077; printf '%s\n' 'ユーザー名:パスワード' > ~/.config/qwen-webui-auth)  # ほかのユーザーが読めると起動時に警告する
  .venv/bin/python scripts/webui.py --auth-file ~/.config/qwen-webui-auth
  ```

  Gradio のログイン画面が出る。通信は HTTP のままなので、パスワードと画像は暗号化されずに流れる。信頼できる LAN の中だけで使う
- この端末の中だけで使うときは `--host 127.0.0.1` を付ける。その場合、別のマシンからは `ssh -L 7860:127.0.0.1:7860 <サーバー>` で転送する
- 変わるのは UI だけ。vLLM サーバー（`serve.sh`、8091）は今までどおり `127.0.0.1` だけで待ち受け、UI はこの端末の中でサーバーにつなぐ
- Gradio の公開リンク（`share=True`）は使っていない。インターネットへの公開は対象外
- ファイアウォールを有効にしている場合は、7860 番を LAN からだけ許可する（ufw の例。サブネットは環境に合わせる）

  ```bash
  sudo ufw allow from 192.168.1.0/24 to any port 7860 proto tcp
  ```

## 参考画像から生成する

参考画像とプロンプトから画像を作る（image-conditioned generation）。参考画像の構図や被写体を保ったまま、プロンプトで指定した内容に変えたいときに使う。
`cli.py` と `webui.py` は、参考画像があれば `POST /v1/images/edits` へ multipart/form-data で送り、無ければ今までどおり
`POST /v1/images/generations` へ送る。

**VRAM 16 GB では、サーバーを full-layer で起動しておく（既定の Q5_K_M・full-layer のままでよい）。** 参考画像を入れると、DiT が扱うトークンが参考画像の分（1024×1024 相当で約 4,000）増え、
te-layer では VRAM が足りない（下の実測）。量子化を Q4_K_M まで強めても te-layer では収まらない。
full-layer は重みが小さいほど速く、Q5_K_M は Q8_0 より 1 割強短い（[比較](how-it-works.md#量子化を強めれば-te-layer-で使えるか)）。

```bash
scripts/serve.sh 8091          # 既定の Q5_K_M・full-layer。画質を優先するなら QWEN_QUANT=Q8_0 を付ける
.venv/bin/python scripts/cli.py --image photo.png "Turn this into a snowy winter scene at night" --negative-prompt " "
.venv/bin/python scripts/cli.py --image a.png --image b.png "Put the cat from the first image on the sofa in the second image"
```

対話モードでは、次のコマンドで参考画像を差し替えられる。空白を含むパスは引用符で囲む。

| コマンド | 内容 |
|---|---|
| `:image <パス>...` | 参考画像を差し替える（最大 4 枚）。読めないパスがあれば、今の参考画像のまま |
| `:image clear` | 参考画像を外す（text-to-image に戻る） |
| `:image` | 今の参考画像を表示する |

- **参考画像の形式**: PNG・JPEG・WebP は、そのままサーバーへ送る。iPhone の HEIC（HEIF）などそれ以外の形式は、
  JPEG（透過があれば PNG）に変換してから送る（`pillow-heif` を使う。`requirements.txt` に入っている）。
  iPhone の縦向きの写真のように EXIF で回転を指定している画像も、回転を反映して変換する。変換しないと縦横が逆のまま届き、
  「参考画像に合わせる（auto）」のサイズも縦横が逆になる。変換した画像には EXIF（撮影場所などを含む）を残さない。
  Web UI では追加した時点で変換し（ブラウザは HEIC を表示できないため）、一覧には `<元の名前>_converted.jpg` で出る。
  保存先の `refs/` と `history.jsonl` には、変換後の画像（サーバーへ送った中身）を残す
- **プロンプトで参考画像を指す**: 渡した順に「the first image」「the second image」と書く。パイプラインは渡した順に
  `<image1>`・`<image2>`… のラベルを付けてからプロンプトを渡す。ファイル名はモデルに届かないので、「test1.jpg の人物」のようには指せない。
  順番は `--image` を書いた順（`:image` ではパスを並べた順）、Web UI では一覧に並んだ順（[参考画像の順番](#参考画像の順番)）。
  `image1` と書いても対応は取れるが、試した範囲では「the first image」がいちばん安定し、`image1 (the first image)` のような併記は
  2 枚目の人物の顔が混ざりやすかった（[実測](how-it-works.md#プロンプトで参考画像を指す書き方)）。
  顔が入れ替わったら seed を変える。ベースにする画像の縦横比で出したいときは、それを最後に置くか `--size` を指定する（下の「出力サイズ」）

  ```bash
  .venv/bin/python scripts/cli.py --image person.png --image outfit.png --size 896x1184 --negative-prompt " " \
    "Dress the person in the first image in the outfit worn by the person in the second image. Keep the face, hairstyle, pose and background of the first image unchanged."
  ```

- **出力サイズ**: 既定（`auto`）では、最後の参考画像の縦横比で面積を約 1024×1024 にし、32 の倍数に丸める（4:3 の画像なら 1184×896）。
  パイプラインが参考画像から決める値と同じ。サーバーの `size=auto` は参考画像のピクセルサイズをそのまま使い、大きな写真だと出力も巨大になるので、
  クライアント側で計算して送っている
- **参考画像の扱い**: パイプラインが、どれも約 1024×1024 相当の面積に縮めてから使う。何枚入れても、出力の縦横比は最後の 1 枚で決まる
- **枚数と VRAM**: 参考画像 1 枚ごとに、DiT が全層で保持する K/V が増える。VRAM 16 GB（Q5_K_M・full-layer・CFG 4.0）で収まるのは次のとおり。
  サーバーの起動時に環境変数 `QWEN_PREFIX_KV` で K/V の持ち方を変えられる（`run_job.sh` にも渡る）

  | `QWEN_PREFIX_KV` | K/V の持ち方 | 収まる参考画像 | 画質（BF16 との差） |
  |---|---|---|---|
  | `auto` | BF16 | 1 枚 | （基準） |
  | `fp8_v`（既定） | V だけ FP8 | 2 枚 | PSNR 43 dB 前後。見た目は変わらない |
  | `fp8` | K と V を FP8 | 3 枚（VRAM ピーク 15.2 GB で余りが少ない） | PSNR 35 dB 前後。細部が少し変わる |

  4 枚はどれでも収まらない（推測。`fp8` の 3 枚で上限近くまで使った）。詳しくは[実測](how-it-works.md#参考画像を複数使う場合)。
  この表は UC 版の CFG 4.0 で測った。Turbo 版の既定の CFG 1.0 はネガティブ側を計算しないぶん少なく、`fp8_v` のままで
  2 枚は 10.9 GB、3 枚も 14.2 GB で収まった（3 枚は 1 例。[実測](turbo-compare.md#既定の構成での検証参考画像を含む2026-11-08)）
- **記録**: 参考画像は保存先の `refs/<SHA-256 の先頭 16 文字>.<拡張子>` にコピーし（同じ内容なら 1 回だけ）、`history.jsonl` の `images` に
  元のファイル名・SHA-256・ピクセルサイズ・コピー先を残す。参考画像なしの行には `images` が無い

```json
{"file": "001_seed1.png", "prompt": "...", "seed": 1, "size": "1184x896", ...,
 "images": [{"name": "cafe.png", "sha256": "e0045d8e...", "size": "1024x768", "saved_as": "refs/e0045d8ebc802983.png"}]}
```

- 参考画像に、実在の人物の写真や他者の著作物を使わない

## 画像の説明文を作る（image-to-text）

画像を渡して、その説明文（テキスト）を作らせる。画像の生成・編集と**同じサーバーのまま**使え、モデルを読み込み直す必要はない。
Qwen-Image-2.1 の text encoder は画像も読める言語モデル（Qwen3-VL 8B）そのもので、文章を出す層（`lm_head`）まで入っているので、
サーバーが読み込み済みの text encoder にそのまま文章を作らせている（仕組みは [仕組み](how-it-works.md#vllm-omni-へのパッチ)）。
追加の VRAM・RAM はほぼ要らない（full-layer で VRAM のピーク 6.9 GB）。

```bash
.venv/bin/python scripts/describe.py photo.jpg                                   # 既定の指示「この画像を詳しく説明してください。」
.venv/bin/python scripts/describe.py photo.jpg -p "Describe this image as a detailed English prompt for an image generation model."
.venv/bin/python scripts/describe.py a.png b.png -p "2 枚の違いを一文で答えてください。" --max-tokens 128
```

説明文は標準出力に、所要時間とトークン数は標準エラーに出る。Web UI では「画像の説明」タブを使う。できた説明文は
「この説明文を生成のプロンプトに入れる」で「生成」タブのプロンプトに入れられる。

API は `POST /v1/images/describe`。JSON（`image` に base64 か data URL の文字列、またはその配列）でも、
`/v1/images/edits` と同じ multipart/form-data（`image` か `image[]`）でも送れる。

```bash
curl -s http://127.0.0.1:8091/v1/images/describe -F image=@photo.jpg -F prompt="何が写っていますか？" -F max_tokens=128
# {"created": ..., "text": "...", "usage": {"prompt_tokens": 1043, "completion_tokens": 30, "total_tokens": 1073}, "seconds": 21.1}
```

| 項目 | 既定 | 内容 |
|---|---|---|
| `image` | （必須） | 画像 1〜4 枚。1024×1024 相当より大きければ縮めてから渡す。透過は白地に合成する |
| `prompt` | この画像を詳しく説明してください。 | 指示 |
| `max_tokens` | 512 | 生成する最大トークン数（1〜4096）。達すると文の途中で切れる |
| `temperature` | 0 | 0 で毎回同じ文。正の値でサンプリングする（`top_p`・`seed` も指定できる） |
| `resident_layers` | -1 | 説明文を作る間だけ GPU に置いたままにする層数。-1 は空き VRAM から自動、0 は置かない（下の「速さ」）。既定は環境変数 `QWEN21_DESCRIBE_RESIDENT_LAYERS` で変えられる |

- **速さは、空いている VRAM で決まる。** text encoder は 1 層ずつ CPU から GPU へ送りながら動かすので、そのままでは 1 トークンごとに
  全 36 層（約 14 GB）の転送が入る（プロファイルで CUDA 時間の 95% が転送だった）。そこで説明文を作る間だけ、空き VRAM に収まる数の層
  （余白 2.5 GiB を残す。`QWEN21_DESCRIBE_MARGIN_GIB` で変えられる）を GPU に置いたままにして転送を減らし、終わったら元に戻す。
  RTX 4090 Laptop・1024×1024 相当の画像 1 枚・128 トークンでの実測（2026-11-09）:

  | サーバー | 置いたままにした層 | 1 秒あたりのトークン | 128 トークンの時間 |
  |---|---:|---:|---:|
  | Q5_K_M・full-layer（既定） | 0 | 1.41 | 91 秒 |
  | Q5_K_M・full-layer（既定） | 23（自動） | 3.1〜3.5 | 37〜41 秒 |
  | Q8_0・te-layer | 0 | 1.42 | 90 秒 |
  | Q8_0・te-layer | 4（自動。DiT が常駐していて空きが少ない） | 1.5〜1.6 | 81〜87 秒 |

  入力の画像は約 1,040 トークン（`cafe_snow_cat.jpg` は約 360 トークン）になる。置いたままにする層の数を変えても、
  temperature 0 の説明文は同じだった。VRAM のピークは full-layer で 15.7 GB まで上がる（空きを使い切る設計のため）
- **説明文を作っている間は、画像の生成も待たされる。** サーバーは 1 件ずつ処理する。逆も同じ
- **説明文を挟んでも画像の生成には影響しない。** full-layer と te-layer のそれぞれで、説明文（層を置いたまま）と text-to-image・参考画像からの生成を
  3 回ずつ交互に流し、同じ条件・シードの画像が説明文の前と画素まで一致すること、待機中の VRAM が毎回同じ値に戻ることを確かめた。
  わざと全 36 層を置かせて VRAM 不足にした後（HTTP 507 が返る）も、説明文・画像の生成とも同じ結果になった
- 日本語の説明はおおむね自然だが、「茶壺（ちゃつぼ）」のように中国語寄りの語が混ざることがある
- text encoder の重みは画像生成用に配布されたもので、公式の Qwen3-VL-8B-Instruct と同じかは確かめていない

## 生成した画像を編集する（編集タブ）

Web UI の「編集」タブで、生成した画像を指示どおりに直す。Qwen-Image-2.1-Turbo は、text-to-image と同じ 8 ステップ・CFG 1.0 のまま画像の編集もできる
（[Turbo のモデルカード](https://huggingface.co/Qwen/Qwen-Image-2.1-Turbo)）。編集はサーバーの `POST /v1/images/edits`（[参考画像から生成する](#参考画像から生成する) と同じ API）で行うので、
画像の生成・[説明文](#画像の説明文を作るimage-to-text)・編集のどれもが、同じサーバーのまま使える（サーバーの再起動もモデルの読み込み直しも要らない）。

1. 元画像を入れる。「生成」タブの「選んだ画像を編集する」（選ばなければ最新の 1 枚）か、「履歴」タブで画像を選んで「この画像を編集する」を押すと、
   その画像を持って「編集」タブに移る。ほかの画像はタブに直接アップロードする
2. 「編集する場所」を選ぶ
   - **全体を編集**: 元画像だけを送り、指示をそのまま使う（背景や画風を変える、言葉で指せる物を直す）
   - **赤い印で囲んだ場所だけ編集**: 画像の上に赤いブラシで編集したい物を丸く囲む。印を描き込んだ画像を送る
3. 指示を英語で書いて「編集」を押す。印のときは、**編集する物を円で指して書く**（`Change the color of the circled mug to green.`）。
   送るときは指示の後ろに `Remove the red circle. Keep everything else unchanged.` を足す（送るプロンプトは指示の下に出る）
4. 結果を選んで（選ばなければ最新の 1 枚）「…続けて編集する」を押すと、結果を元画像にして続けて直せる

- 出力のサイズは元画像に合わせる（32 の倍数に丸め、画素数が 1024×1024 の 1.5 倍を超える画像は縦横比を保って縮める）
- ステップ数・CFG・シード・枚数は、サイドバー（生成のオプション）の値を使う
- 保存先と `history.jsonl` は「生成」タブと同じ。`edit` に指定方法（`whole` / `mark`）・指示・元画像のパスを、`images` と `refs/` に送った画像（印を描き込んだ画像）を残す。
  「履歴」タブでは「編集」「編集の指示」「元画像」も出る。「この条件を生成フォームに読み込む」で、送った画像を参考画像にして作り直せる
- 「生成」「履歴」タブから送った画像は、エディタに表示した画像ではなく元のファイルの画素を送る（エディタの画像はブラウザを経由して画素が ±1〜2 ずれるため）。
  印も、エディタの合成結果ではなく、元画像に描いた印を重ねて作る。続けて編集したとき、送る画像は前の結果と画素まで一致した
- 1 枚 12〜13 秒（RTX 4090 Laptop・Q5_K_M・full-layer・1024×1024。ホストが混んでいると 25 秒前後）

### 検証（2026-11-09）

RTX 4090 Laptop、既定のサーバー（Turbo 版・Q5_K_M・full-layer）。画像と数値は [doc/results/edit-20261109/](results/edit-20261109/)。

**場所の指定は、指示の書き方で決まる。** 白いマグカップ 3 つの画像で 1 つを緑に、白・緑・白の画像で白い 1 つを赤にさせ、ほかのマグカップの色が変わらなかったかを数えた。

| 指定方法と指示 | 結果 |
|---|---|
| 全体・`Change the color of the middle mug to green.`（白 3 つ） | 6 回中 5 回（残り 1 回は下記のざらつき） |
| 印・`Change the color of the mug inside the red circle to green. Remove the red circle. …`（白 3 つ） | 6 回中 5 回（同上） |
| 印・`Change the color of the mug to red.`（白・緑・白で左を囲む） | **4 回中 0 回**。囲んでいない緑のマグカップが赤くなった |
| 印・`Change the color of the circled mug to red.`（同上） | **4 回中 4 回** |
| 印・`circled` で書き、左・中央・右を囲む（白 3 つ・白緑白の計 4 通り） | **16 回中 16 回**。印は出力に残らなかった |
| 全体・`Change the color of the white mug on the left to red.`（白・緑・白） | 4 回中 2 回（残り 2 回も左だけが変わったが、赤が薄い） |

- 「赤い円の内側だけを編集する」などの前置きを足すと、`circled` と書いても 4 回中 0〜3 回に下がった。定型文は後ろに足すだけにしている
- 印は半透明で塗っても範囲は合うが、塗りの赤みが混ざって色が変わる（緑が明るくなった）。線で囲むほうがよい
- **マスク画像は使えなかった。** 公式のモデルカードには「別のマスク」でも場所を指定できるとあるので、元画像と白黒のマスク画像の 2 枚を渡して
  「2 枚目の白い範囲だけを編集する」と書いたが、`Change the color of the mug to green.` では 8 回中 0〜2 回しか範囲内に収まらず、ほかのマグカップも緑になった。
  指示で物を名指しすれば収まった（6 回中 5 回）が、印で足りるので UI には入れていない。2 枚を渡すぶん、1 枚の時間も約 2 倍（27 秒）になる
- **シードによっては、画像全体がざらついて失敗する。** 試した 3 つの画像それぞれで、1 つのシードだけが失敗した（果物の画像の seed 1、白 3 つの seed 5、
  白・緑・白の seed 2。それぞれ 2〜6 個のシードを試した中で）。同じ画像・同じシードなら、指定方法や指示を変えても失敗した。
  そのときはシードを変えるか、枚数を 2 枚以上にする。量子化（Q5_K_M）やオフロードとの関係は調べていない

**再起動なしで行き来できる。** 同じサーバーで、text-to-image → 編集 → 説明文 → text-to-image → 編集 → 説明文 → 編集 → text-to-image の順に流し、
同じ条件・シードの text-to-image と編集が、毎回 1 回目と画素まで一致することを確かめた。この節の検証はすべて 1 つのサーバーで行い、その間サーバーは一度も再起動していない。

## オフライン生成（generate.py）

サーバーを使わず、スクリプトの中で推論エンジンを直接起動して生成する。毎回モデルのロード（約 50 秒）が入るので、
まとまった枚数をファイルから作るときに向く。

```bash
.venv/bin/python scripts/generate.py --prompt "A ceramic teapot on a wooden table"
.venv/bin/python scripts/generate.py --prompt-file prompts/sample.txt --run-name sample   # 1 行 1 プロンプト
```

`--model`（`turbo` / `uc`。既定は `QWEN_MODEL`、無ければ `turbo`）・`--height` / `--width`（既定 1024）・
`--steps`（Turbo 版は 8、UC 版は 50）・`--cfg-scale`（Turbo 版は 1.0、UC 版は 4.0）・`--negative-prompt`・`--seed`（42。プロンプトごとに +1）・
`--num-images`（プロンプトごとの枚数）が使える。出力は `outputs/<日時>[_ラベル]/` に `<プロンプト番号>_<枚番号>_seed<シード>.png` と、
量子化・オフロード方式・条件・所要時間・各ライブラリのバージョンを記録した `run.json`。

量子化とオフロード方式を固定したいときは `--quant`（`Q8_0` / `Q6_K` / `Q5_K_M` / `Q4_K_M` / `Q4_0`。UC 版は `BF16` も）と
`--offload`（`none` / `te-layer` / `full-layer`）を渡す。`serve.sh` と `download.sh` では、同じ指定を環境変数 `QWEN_MODEL`・`QWEN_QUANT`・`QWEN_OFFLOAD` で行う。
固定した量子化は、先に `QWEN_MODEL=<モデル> QWEN_QUANT=<量子化> scripts/download.sh` で取得しておく。
