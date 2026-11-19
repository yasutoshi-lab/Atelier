# 導入とトラブル対処

## setup.sh で導入から起動までまとめて行う

リポジトリ直下の `./setup.sh` を 1 回流すと、次の 4 段を順に進める。

| 段 | 中身 | 2 回目以降 |
|---|---|---|
| 1. `.venv` の構築 | `scripts/setup.sh`。ドライバに合う vLLM・PyTorch のビルドを選んで入れる（[下記](#setupsh-が選ぶビルド)） | 同じビルド・同じ依存（`requirements.txt`・`plugin/pyproject.toml`）なら飛ばす |
| 2. モデルの選択 | `scripts/autoconfig.py`。`--mode` の予算（RAM・VRAM の総容量の割合）に収まる DiT・TE の量子化とオフロード方式のうち、画質のもっとも高いものを選ぶ。選んだ構成を 3 秒間表示する | 毎回出す |
| 3. 取得 | `scripts/download.sh`。選んだ GGUF とベースモデルを HF キャッシュへ。取得する前に、要る容量・空き・所要時間の目安を出して確認する | 取得済みなら飛ばす |
| 4. サーバーの起動 | `scripts/serve.sh`。既定はこの端末で動かし続け、Ctrl-C で止まる | 同じポートでサーバーが動いていれば起動しない |

```bash
./setup.sh                  # 全部
./setup.sh --yes            # 取得の確認を省く（端末から流さないとき・自動化するときは必須）
./setup.sh --background     # サーバーを裏で起動し、受付できるまで待って終わる（ログは logs/serve-<日時>.log。止めるときは表示される kill を使う）
./setup.sh --no-serve       # 取得まで
./setup.sh --no-download    # 取得しない（取得済みのモデルで起動する）
./setup.sh --detect         # 端末の判別と、選ぶモデルを表示するだけ（.venv が無ければ判別だけ）
./setup.sh --mode accuracy  # 画質を優先し、RAM 92%・VRAM 97% まで使う（既定は balance: RAM 60%・VRAM 97%）
./setup.sh --port 8092      # サーバーのポート（既定 8091）
./setup.sh --model-type minimax  # モデル種別（qwen: Qwen-Image-2.1（既定）、minimax: MiniMax-H3-Image）
./setup.sh --gpu 1          # 使う GPU（nvidia-smi の番号。既定は 0 番）。環境変数 ATELIER_GPU でも指定できる
./setup.sh --allow-busy-gpu # 使う GPU をほかのプロセスが使っていても止まらない
./setup.sh --recreate       # .venv を作り直す（--reinstall・--variant も scripts/setup.sh に渡す）
```

- `--mode` は `accuracy`（画質を優先。RAM の総容量の 92%・VRAM の 97% まで）と `balance`（既定。RAM 60%・VRAM 97%。ほかの作業もできるように RAM を抑える）。
  環境変数 `QWEN_MODE` でも指定でき、`download.sh`・`serve.sh`・`scripts/service.sh` もこの値で選ぶ。選び方と机上の選択結果は [仕組み](how-it-works.md#量子化とオフロード方式の自動選択)
- Turbo 版では、予算に収まらなければ text encoder も GGUF（`text_encoder/TE-*.gguf`）にする。`download.sh` が取得し、`serve.sh` が使う。
  RAM が 6〜12 GiB ほど減る代わりに画質は少し下がり、K-quant（Q8_0〜Q4_K_M）では参考画像ありの編集が遅くなる（[計測](quant-gguf.md)）
- `--model-type` はモデル種別（`qwen`: Qwen-Image-2.1（既定）、`minimax`: MiniMax-H3-Image。#136）。環境変数 `ATELIER_MODEL_TYPE` でも指定でき、
  `download.sh`・`serve.sh`・`scripts/service.sh`・`scripts/run_job.sh`・`compose.yaml` もこの値で選ぶ。
  `minimax` のときにできることと使えないことは [使い方](usage.md#minimax-h3-image-を動かしているとき)（[モデル種別](how-it-works.md#モデル種別)）
- モデル・量子化・オフロード方式は、環境変数 `QWEN_MODEL`・`QWEN_QUANT`（DiT）・`QWEN_TE_QUANT`（TE。`BF16` も GGUF）・`QWEN_OFFLOAD` で固定できる（`serve.sh` と同じ）。
  固定していない部分だけを選ぶ。手元の GGUF を直接使うときは `QWEN_TE_GGUF` にパスを指定する（[仕組み](how-it-works.md#vllm-omni-へのパッチ)。見積もりには入らない）
- **予算に収まる組み合わせが無いとき（固定した組み合わせが収まらないときも）は、エラーで止まる。**
  メッセージに、モード・予算・構成・見積もりと、次に試すこと（`--mode accuracy`、小さい量子化の指定）を出す
- **サーバーがロード中に落ちたとき・`QWEN_LOAD_TIMEOUT` 秒（既定 600）待っても受付できないときは、1 段下の組で 1 度だけ起動し直す（#104）。**
  1 段下の組は、画質の順位で次の組のうち見積もりのメモリが少ないもの（[仕組み](how-it-works.md#量子化とオフロード方式の自動選択)）。
  それも失敗したら止まる。切り替えずに止めるときは `QWEN_FALLBACK=0`
- RAM が 20 GB 前後の端末では、自動で選ぶ量子化はどれも予算に収まらないので、IQ3・IQ2 系から選ぶ（#131）
- `scripts/run_job.sh` などのメモリ上限（MemoryHigh・MemoryMax の小さいほう）の中で流すと、上限が総容量の代わりになる（run_job.sh の既定 MemoryHigh=44G・balance なら RAM の予算は 26.4 GiB）
- 取得の確認は、端末から流したときだけ出す。パイプや systemd など端末の無いところでは、`--yes` を付けないと取得の前で止まる。
  空きが要る容量＋1 GB に満たないときは、確認の前に止まる
- dev・local の Web アプリは、vLLM のサーバーを起動しない。Web アプリは `pnpm start:*`（[下記](#web-アプリを導入する)）で別に起動する
- 各段は単独でも使える（`scripts/setup.sh`・`python3 scripts/autoconfig.py`・`scripts/download.sh`・`scripts/serve.sh`）

## setup.sh が選ぶビルド

vLLM と PyTorch は CUDA のバージョンごとに別のビルドが配布されている。`setup.sh` はドライバが対応する CUDA のバージョンを読み、
合うビルドを `.venv` に入れる。端末に依存しないもの（vllm-omni・vllm-gguf-plugin・huggingface_hub・`plugin/`）は `requirements.txt` で固定している。
CUDA Toolkit は要らない。CUDA のランタイムは PyTorch とともに `.venv` に入るので、必要なのは NVIDIA ドライバだけだ。

| ドライバの対応 CUDA | 選ぶビルド | vLLM 0.33.0 | PyTorch 2.14.0 |
|---|---|---|---|
| 13.0 以上（ドライバ 580 以上） | `cu130` | PyPI の標準版 | cu130 版 |
| 13.0 未満（ドライバ 575 など） | 中止 | 配布物なし（ドライバを 580 以上に上げる） | |

vLLM 0.33.0 から、CUDA 12.9 版（`+cu129` の wheel と `-cu129` のイメージ）は配布されなくなった（vllm#62575）。
vLLM-Omni の MiniMax-H3-Image 対応は vLLM 0.33.0 が前提なので、このリポジトリも 2026-11-16 に `cu129` をやめた（#90）。
ドライバが CUDA 13 未満なら、`setup.sh` はドライバの更新を求めて止まる。
compute capability 8.0 未満の GPU・Jetson・glibc 2.28 未満・x86_64 と aarch64 以外の CPU では、入れる前に止める。

入れ終わると GPU で BF16 の行列積を 1 回流して確かめ、判別結果と入った版を `.venv/device-profile.json` に残す。
既存の `.venv` が別のビルドで作られていれば、自動で作り直す。

```bash
scripts/setup.sh --detect          # 判別結果だけ表示
scripts/setup.sh --dry-run         # 空の一時環境で依存を解決し、入る版を表示するだけ
scripts/setup.sh --variant cu130   # ビルドを手動で指定（今は cu130 だけ）
scripts/setup.sh --recreate        # .venv を作り直す
```

実機で構築まで通したのは、`cu130`（ドライバ 580・620、RTX 4090 Laptop・RTX 3060。vLLM 0.33.0 は 2026-11-16）。
`cu129`（ドライバ 575、RTX A6000）は vLLM 0.32.0 まで使えた（2026-11-09）。

## download.sh が取得するもの

`download.sh` は、`autoconfig.py` が選んだ DiT と text encoder の GGUF を 1 つずつと、TE のビジョン部（`text_encoder/mmproj-F16.gguf`、1.16 GB）・
VAE（`vae/`、0.68 GB）を GGUF のリポジトリから、ベースモデル `Qwen/Qwen-Image-2.1` の設定類（約 16 MB）を HuggingFace のキャッシュへ取得し、
GGUF のリポジトリのファイルを配布元の `SHA256SUMS` と照合する。ベースモデルの重み（DiT・text encoder・VAE）は取得しない（UC 版は
text encoder と VAE をベースモデルから取得する）。量子化を固定したいときは `QWEN_QUANT=Q4_K_M scripts/download.sh` のように指定する。
GGUF は既定で Turbo 版（`yasutoshi-lab/Qwen-Image-2.1-Turbo-GGUF` のリビジョン `90c6664` の `transformer/DiT-*.gguf`）を取得する。
`QWEN_TE_QUANT=Q8_0` のように text encoder の量子化も固定できる（サーバーもそれを使う）。
UC 版は `QWEN_MODEL=uc scripts/download.sh` で、リビジョン `7959e65` に固定して取得する（配布元の `main` は Turbo 版に差し替わっている。#5）。
MiniMax-H3-Image は `scripts/download.sh --model-type minimax`（または `ATELIER_MODEL_TYPE=minimax`）で、`yasutoshi-lab/MiniMax-H3-Image-GGUF`
のリビジョン `2d29043` から DiT・text encoder の GGUF と mmproj・VAE（予算に収まる組では text encoder の残層も。下の節）を、ベースモデル `MiniMaxAI/MiniMax-H3-Image` のリビジョン `5f90473`
から設定類（約 24 MB）を取得する。
回線によっては、HuggingFace の xet 方式の取得が途中で止まる。そのときは `HF_HUB_DISABLE_XET=1` を付けて HTTP で取り直す。

`HF_HOME` や `HF_HUB_CACHE` でキャッシュの場所を変えるなら、`download.sh` と実行時の両方で同じ値にする。
後述の `run_job.sh` はこれらの変数を引き継がない。

## MiniMax-H3-Image の説明文・翻訳

MiniMax-H3-Image で説明文・翻訳を使うには、text encoder の残層（`text_encoder_tail/TE-*-tail.gguf`、#153）が要る。
`autoconfig.py` は、残層の大きさを RAM の見積もりに足しても `--mode` の予算に収まる組では、残層も選ぶ（`download.sh` が取得し、`serve.sh` が読む）。
選んだかどうかは、`autoconfig.py` の表示の「説明文・翻訳」の行に出る。

| 残層 | 大きさ |
|---|---:|
| BF16 | 13.65 GB |
| Q8_0 | 7.25 GB |
| Q6_K | 5.60 GB |
| Q5_K_M | 4.87 GB |
| Q4_K_M | 4.19 GB |
| IQ4_XS | 3.64 GB |
| IQ3_S | 2.94 GB |
| IQ3_XXS | 2.61 GB |
| IQ2_S | 2.08 GB |
| IQ2_XS | 1.99 GB |

- VRAM の小さい GPU では遅い。RTX 3060 12 GB では、画像 1 枚の説明文（200 トークン）に約 9 分、短い翻訳に約 35 秒かかった
  （[仕組み](how-it-works.md#minimax-h3-image-の説明文翻訳te-の残層)）
- 予算に収まらない組では残層を読まず、説明文・翻訳は使えない（Web アプリは「説明」の画面と翻訳のボタンを出さない）。画像の生成の組は変わらない。
  RAM 48GB の端末の accuracy（DiT Q6_K × TE IQ3_S）もこれに当たる。説明文・翻訳を使うなら、DiT を一段下げる
  （`QWEN_QUANT=Q4_K_M ./setup.sh --model-type minimax --mode accuracy`。残層ありの見積もり 42.3 GiB で、実測でも動いた）
- ベンチマークの記録は、残層なし（#95）と残層あり（#153）を分けて残している（[端末ごとの生成速度](benchmarks.md#minimax-h3-image)）
- 使わないなら `ATELIER_H3_TEXT=0 ./setup.sh --model-type minimax` で、残層を取得も読み込みもしない（RAM が減る）
- 残層を直接指定するときは `QWEN_TE_TAIL_GGUF=<パス>`（空にすると読まない）。本体の text encoder と同じ量子化のものを使う
- リビジョン `d81200f` までの GGUF を取得済みの端末は、`scripts/download.sh` を流し直す（ファイルの中身は同じなので、取得し直しにはならず、
  新しいリビジョンのキャッシュにつなぎ直すだけ）

## MiniMax-H3（動画＋音声）で動かす

`--model-type minimax-video` で、動画（音声つき）を作るモデル MiniMax-H3 を動かす（#158・#160）。
1 つのサーバーで動かせるのは 1 つのモデル種別なので、画像（Qwen-Image-2.1・MiniMax-H3-Image）と動画は、サーバーを起動し直して切り替える。

```bash
./setup.sh --model-type minimax-video --mode accuracy
```

- 取得するもの: `yasutoshi-lab/MiniMax-H3-GGUF`（リビジョン `abf0cfd`）の DiT・text encoder の GGUF、mmproj（1.2 GB）、
  動画の VAE の重み（`vae/source/model.safetensors`、F32 で 10.4 GB）と、`MiniMaxAI/MiniMax-H3`（リビジョン `0919fb6`）の `FL2VA/` の
  設定類・同梱の VAE のコード・音声の VAE（合わせて約 0.64 GB）。text encoder と mmproj は MiniMax-H3-Image と同じファイル
- **同梱のコードを実行する。** 動画・音声の VAE は、公式のリポジトリに同梱の Python のコードで読む（vLLM の `--trust-remote-code`）。
  #158 で中身を確かめた（通信・外部コマンド・pickle の読み込みは無い）リビジョンに固定している
- **ロードに時間がかかる。** GGUF を HDD に置くと 10 分ほど（#158 で 400〜640 秒）。`serve.sh` は起動待ちの上限を 3600 秒に延ばす
  （`ATELIER_INIT_TIMEOUT` で変えられる）。`setup.sh` の待ち（`QWEN_LOAD_TIMEOUT`）も既定 3600 秒にする
- 説明文・翻訳は使えない（text encoder の残層を読まない）。プロンプトは英語で書く

必要なメモリの目安（#158 の実測。full-layer、864×480・4.5 秒の動画）:

| 端末 | DiT × TE | RAM | VRAM のピーク | 1 本（4.5 秒）の時間 |
|---|---|---:|---:|---:|
| RTX 4090 Laptop 16GB・RAM 64GB | IQ3_S × IQ3_S | 41.0 GiB | 15.3 GB | 約 260 秒（先頭のフレームから約 280 秒） |
| 同上 | IQ2_XS × IQ2_XS | 33.7 GiB | 15.1 GB | 約 256 秒（画質が大きく崩れる） |
| RTX PRO 6000 96GB（オフロードなし） | Q8_0 × Q8_0 | — | 78.8 GB | 約 72 秒 |

- **`--mode accuracy` は、収まる限界の組から 2 段下げる。** 動画は長さ・解像度で使うメモリが大きく変わるので、予算に収まる最良の組から
  DiT・TE とも量子化を 2 段下げた組を選ぶ（RAM 64GB・VRAM 16GB なら、DiT Q4_K_M × TE Q6_K から DiT IQ3_S × TE Q4_K_M）。
  `QWEN_QUANT`・`QWEN_TE_QUANT` で指定した側は下げない。`--mode balance` は下げない
- RAM 64GB の端末の `--mode balance`（RAM の 60%）では、収まる組が無い（IQ3_S × IQ3_S でも見積もり約 42 GiB）。`--mode accuracy` で動かす
- **VRAM 16GB では、480p で約 7 秒までが目安**（#160、DiT IQ3_S × TE Q4_K_M）。6 秒（141 フレーム）は最後まで作れた（345.6 秒）。
  7 秒（175 フレーム）までは最後まで作れ、8 秒（192 フレーム）から上は 1 ステップ目で VRAM が足りなくなった。768p は長さによらず作れなかった（画素数が約 2.5 倍）
- 長い動画で VRAM が足りずに落ちると、PyTorch の確保の断片化が残り、そのあとは短い動画でも落ち続けた。`serve.sh` は動画のモデルで
  `PYTORCH_CUDA_ALLOC_CONF=expandable_segments:True` を付ける（付けると、落ちたあとも次の要求から元どおり動いた）
- 動画の VAE は F32 のまま RAM に置かれる（BF16 にすれば約 5 GB 減る見込み。推測。未対応）
- 動画の延長（[使い方](usage.md#動画の続きを作る延長163)。#163）は、vLLM-Omni の `continue_from` を使う。vLLM は完了した動画の潜在表現を
  プロセスのメモリ（RAM）に最新 16 本まで残す（`latent_cache_clips`）。vLLM を起動し直すと消える。
  Web アプリは、続きに使えるよう vLLM 側の動画（mp4）を新しい 16 本まで消さずに残し、それより古いものは消す
- 続きは元の動画の末尾 22 フレームを重ねて作るので、1 回に作る区間は「延ばす長さ＋22 フレーム」。VRAM 16GB・480p では、区間が
  175 フレーム（約 7 秒）に収まる、延ばす長さ約 6 秒までが目安（RTX 4090 Laptop で区間 175 フレームまで確認）

## Web アプリを導入する

Web アプリ（`apps/web` の Next.js・`apps/api` の FastAPI・PostgreSQL）は、`./setup.sh` で入る vLLM のサーバーとは別に起動する。
手順の要約は [README](../README.md#クイックスタート)。ここでは、それぞれの段の中身と、つまずきやすい点を書く。

### 道具をそろえる

| 道具 | 確かめるコマンド | 動作を確かめた版 | 使う起動 |
|---|---|---|---|
| Node | `node -v` | 24 | すべて |
| pnpm | `pnpm -v` | 11.22（`corepack enable pnpm` で `package.json` の版が入る） | すべて |
| uv | `uv --version` | 0.12.5 | dev・local |
| Docker・Compose | `docker compose version` | Docker 29・Compose v5.4 | すべて（PostgreSQL） |
| NVIDIA Container Toolkit | `docker run --rm --gpus all ubuntu nvidia-smi` で GPU が見える | 1.20 | container |

PostgreSQL をホストに入れる必要はない。dev・local でも `compose.yaml` の `db` だけをコンテナで起こす。
Backend の Python 環境は `apps/api/.venv`（uv が初回に作る）で、vLLM 用のルートの `.venv` とは別。

モデルは、どの起動でも先にホストで取得しておく。コンテナの vLLM は HF キャッシュを読み取り専用で使い、取得はしない。

```bash
./setup.sh --no-serve   # .venv の構築・モデルの選択・取得まで（サーバーは起動しない）
pnpm install            # apps/web の依存（dev・local）
```

### `.env` を作る

```bash
cp .env.example .env
openssl rand -hex 32    # 出力を SESSION_SECRET に貼る
```

| 変数 | 必須 | 内容 |
|---|---|---|
| `SESSION_SECRET` | ○ | Cookie と一時トークンの署名鍵。32 バイト未満だと Backend が起動しない。無いとログインの口が 503 を返す |
| `GITHUB_CLIENT_ID`・`GITHUB_CLIENT_SECRET`・`ADMIN_GITHUB_LOGIN`・`GITHUB_REDIRECT_URL`・`GITHUB_ORG` | | GitHub でもログインできるようにするときだけ。[GitHub でのログイン](github-auth-login.md#2-env-に書く) |
| `DB_PASSWORD` | | PostgreSQL のパスワード（既定 `atelier`）。**DB を作った後に変えても DB 側は変わらない**ので、変えるなら最初に決める |
| `MAIL_PROVIDER` | | `none`（既定。パスワードの再設定は管理者が一時パスワードを出す）か `smtp`（`MAIL_SMTP_HOST`・`PORT`・`USER`・`PASSWORD`・`FROM`） |

一覧は [設計の 5.6 節](design/app-architecture.md#56-設定環境変数)。優先順位は、実行時の環境変数 → `.env` → `.config/config.<env>.local.json` → `.config/config.<env>.json`。

### 最初の管理者と、ログインできる人

ログインは、既定ではメールアドレスとパスワードで行う。最初の管理者は `pnpm user:create` で作る。オプションは [README](../README.md#3-最初の管理者を作る)。

```bash
pnpm user:create --email you@example.com --role admin              # pnpm start:local の DB（atelier_local）
pnpm user:create --env dev --email you@example.com --role admin    # pnpm start:dev の DB（atelier_dev）
# pnpm start:container の DB（atelier_container）。api のコンテナが動いている間に流す
docker compose --profile all exec api python -m app.cli.create_user --email you@example.com --role admin
```

- ほかの人も、管理者が `pnpm user:create` で作る。`--must-change` を付けると、次のログインでパスワードの変更を求める
- 画面からパスワードだけで新規登録する入口は無い
- パスワードを忘れた人には、管理者が「管理」→「利用者」で一時パスワードを出す（`MAIL_PROVIDER=smtp` なら再設定のメールも送れる）。
  管理者自身が忘れたら `pnpm user:create --email <メール> --update` で上書きする
- 同じメールアドレスで 15 分に 10 回失敗すると、しばらくログインできなくなる

GitHub でもログインできるようにすると、許可一覧・招待リンク・Organization で、本人に登録してもらえる。手順は [GitHub でのログイン](github-auth-login.md)。

### LAN の別の端末から開く

画面（3000）は、どの起動でも `0.0.0.0` で待ち受け、起動時に `LAN から: http://192.168.x.x:3000` と出す。Backend（8000）と PostgreSQL（5432）は、dev・local ではこの端末の中だけで待ち受け、container ではホストに出さない。

- **`ALLOWED_ORIGINS`**: 状態を変える要求（POST など）は、`Origin` がこの一覧に無いと 403（`origin_not_allowed`）で断られる。
  起動スクリプトは `http://localhost:<port>`・`http://127.0.0.1:<port>` と、この端末の LAN の IP を自動で足す。
  ホスト名（`http://atelier.local:3000` など）で開くときは、`.config/config.<env>.local.json` の `origins` に足す（自動の分は残る）。
  `.env` や環境変数に `ALLOWED_ORIGINS` を書くと、自動の分は使われず、その値だけになる
- **GitHub のログイン**（使うときだけ）: `GITHUB_REDIRECT_URL` と OAuth App のコールバック URL を、開く URL にそろえる（[GitHub でのログイン](github-auth-login.md#ほかの-pc-やスマートフォンから開くとき)）
- IP が DHCP で変わると、上の設定がずれる。ルーターで IP を固定するか、ホスト名を使う
- ファイアウォールを有効にしているなら、3000 番を LAN からだけ許可する（`sudo ufw allow from 192.168.1.0/24 to any port 3000 proto tcp`）
- 通信は http のまま（Cookie もパスワードも暗号化されない）。信頼できる LAN の中だけで使う

```jsonc
// .config/config.dev.local.json（git 追跡外。config.dev.json の上に重なる）
{ "origins": ["http://atelier.local:3000"] }
```

### ポートを変える

| 対象 | 環境変数 | `.config/config.<env>.json` の項目 | 既定 |
|---|---|---|---|
| 画面（Next.js） | `FRONTEND_PORT` | `frontend.port` | 3000 |
| Backend（FastAPI） | `API_PORT` | `api.port` | 8000 |
| PostgreSQL（ホスト側） | `DB_PORT` | `db.port` | 5432 |
| vLLM | `VLLM_URL` | `vllm.url` | `http://127.0.0.1:8091` |

```bash
FRONTEND_PORT=3001 API_PORT=8001 pnpm start:dev     # 1 回だけ変える
./setup.sh --background --port 8092 && VLLM_URL=http://127.0.0.1:8092 pnpm start:dev   # vLLM を別のポートで
```

ずっと変えるなら `.config/config.dev.local.json`（local・container なら `config.local.local.json`・`config.container.local.json`）に書く。
画面のポートを変えると、自動で足すオリジンと `GITHUB_REDIRECT_URL` の既定も変わる。OAuth App のコールバック URL も合わせる。
container でホストに出すのは画面だけなので、変えるのは `FRONTEND_PORT` だけでよい（`API_PORT`・`DB_PORT`・`VLLM_URL` は compose の中の値を使う）。

### 起動のオプション

| コマンド | オプション | 内容 |
|---|---|---|
| `pnpm start:dev` | `--keep-db` | Ctrl-C のあとも db のコンテナを止めない |
| `pnpm start:local` | `--keep-db` | 同上 |
| | `--no-build` | `next build` を飛ばし、前回の build をそのまま使う。中継先（`API_PORT`）を変えたときは使わない |
| `pnpm start:container` | `--no-vllm` | vLLM のコンテナを起こさず、ホストで動いている vLLM（`http://host.docker.internal:8091`）につなぐ（下記） |
| | `--check` | 前提（docker・compose・NVIDIA の runtime・`SESSION_SECRET`・HF キャッシュのモデル・ポート）を確かめるだけで終わる |
| | `-- <引数>` | `docker compose up` にそのまま渡す。`pnpm start:container -- -d` で裏で動かす（止めるのは `docker compose --profile all stop`） |

オプションは `pnpm start:local --no-build` のように後ろに付ける。

### container で動かすとき

`pnpm start:container` は `compose.yaml` に `docker/compose.container.yaml` を重ね、`db` → `vllm` → `api` → `web` をコンテナで起こす。
ホストへ出すのは画面のポート（`FRONTEND_PORT`。既定 3000）だけで、db・api・vLLM は compose のネットワークの中でつながる。
起こす前に、docker・compose・NVIDIA の runtime・`.env` の `SESSION_SECRET`・HF キャッシュのモデル・ポートを確かめ、足りなければ直し方を出して止まる（`--check` で確かめるだけもできる）。

- 初回はイメージの build に時間がかかる（vLLM の土台は公式の `vllm/vllm-openai:v0.33.0` で、取得だけで 9 GB 前後）
- vLLM の読み込みには数分かかる。画面は先に開くので、ヘッダーのサーバーの状態が「受付中」になってから生成する（「読み込み中」に送ったジョブは失敗する）
- モデルはホストの HF キャッシュを読み取り専用で使う。先にホストで `./setup.sh --no-serve` を流しておく。コンテナの中では取得しない
- 量子化とオフロード方式は、コンテナの中で `scripts/autoconfig.py` が選ぶ（ホストと同じ規則）。`QWEN_MODEL`・`QWEN_QUANT`・`QWEN_OFFLOAD`・`QWEN_PREFIX_KV` を `.env` か環境変数に書けば固定できる
- ホストで vLLM（`./setup.sh --background`）が動いていると、同じ GPU を取り合う。先に止めるか、`--no-vllm` でそちらを使う
- `--no-vllm` のとき、ホストの vLLM が `127.0.0.1` だけで待ち受けているとコンテナから届かない。`HOST=0.0.0.0 ./setup.sh --background` で起こす。
  vLLM には認証が無いので、8091 番はファイアウォールで LAN から閉じておく（Docker のブリッジからだけ届けばよい）。別のポートなら `VLLM_URL=http://host.docker.internal:<port>`

| 変数 | 既定 | 内容 |
|---|---|---|
| `VLLM_MEM_LIMIT` | `36g` | vLLM のコンテナの RAM の上限。既定の full-layer（約 30 GiB）に合わせてある。量子化・オフロード方式を変えたら合わせる |
| `HF_HUB_CACHE_HOST` | `HF_HUB_CACHE`・`HF_HOME` から決める（ふつうは `~/.cache/huggingface/hub`） | ホストの HF キャッシュの場所 |
| `FRONTEND_BIND` | `0.0.0.0` | 画面を待ち受けるホストのアドレス。この端末の中だけにするなら `127.0.0.1` |

ログは `docker compose --profile all logs -f vllm`（`api`・`web`・`db` も同じ）で見る。ホストの `logs/` には書かない。

### vLLM を別の端末で動かす

アプリ（画面・Backend）と DB は 1 台で動かし、vLLM だけを GPU の大きい別の端末で動かせる（#141）。GPU・RAM の小さい端末では動かせない大きいモデル
（MiniMax-H3-Image など）を使うときの構成。vLLM には認証が無いので、LAN には出さず、SSH のポートフォワードでつなぐ。

| 端末 | 動かすもの | 用意 |
|---|---|---|
| GPU の端末 | vLLM（`serve.sh`） | `./setup.sh --no-serve`（`.venv` とモデル）。待ち受けは既定の `127.0.0.1` のまま |
| アプリの端末 | 画面・Backend・DB | [Web アプリを導入する](#web-アプリを導入する) と同じ。`.venv`・モデル・GPU は要らない |

```bash
# GPU の端末: vLLM を起こす（例: MiniMax-H3-Image。ポートは既定の 8091）
./setup.sh --background --model-type minimax

# アプリの端末: GPU の端末の 127.0.0.1:8091 を、この端末の 127.0.0.1:8091 に転送する（つないでいる間だけ使える）
ssh -N -o ServerAliveInterval=30 -o ExitOnForwardFailure=yes -L 8091:127.0.0.1:8091 <GPU の端末>
#   Azure Arc の端末なら: az ssh arc --resource-group <RG> --name <端末> -- -N -L 8091:127.0.0.1:8091

# アプリの端末: .env につなぎ先を書いて起こす（転送先を別のポートにしたら、そのポート）
echo 'VLLM_URL=http://127.0.0.1:8091' >> .env
pnpm start:local
```

- アプリは、動いているモデル（モデル種別・版・量子化・オフロード方式）を、vLLM の `GET /v1/atelier/server`（プラグインが `logs/server.json` の中身を返す）から読む。
  同じ端末で動かすときは、これまでどおり `logs/server.json` を直接読む。プラグインが古くてこのエンドポイントが無いときは、`/v1/models` のモデル名から
  モデル種別だけを決める（ヘッダーに量子化が出ない）
- 起動のときに、つなぎ先の状態と動いているモデルを出す（`vLLM（http://127.0.0.1:8091）は ready です · minimax · h3 · Q8_0 · te-layer`）
- 転送が切れると、ヘッダーの状態は「停止中」になり、送ったジョブは失敗する（ジョブの画面の「やり直す」で送り直せる）。長く使うときは、
  `autossh` か systemd のサービスで転送をつなぎ直す
- 画像は Backend が vLLM から受け取り、アプリの端末（`DATA_DIR`）に保存する。GPU の端末には残らない
- 両方を systemd のサービスにするときは、GPU の端末で `scripts/service.sh install vllm --now`、アプリの端末で
  `VLLM_URL=http://127.0.0.1:8091 scripts/service.sh install web --now`（[起動時に自動で起動する](#起動時に自動で起動する)）
- 外部の画像生成の API（SaaS）にはつなげない。説明文・翻訳・起動の構成は、このリポジトリのプラグインが vLLM に足すエンドポイントを使う

### 起動方法ごとのデータ

DB と画像の置き場所は、起動方法ごとに分かれている。

| 起動方法 | DB | 画像 |
|---|---|---|
| `pnpm start:dev` | `atelier_dev` | `data/dev/` |
| `pnpm start:local` | `atelier_local` | `data/local/` |
| `pnpm start:container` | `atelier_container` | ボリューム `atelier-data` |

- DB はどれも compose の db（ボリューム `atelier-db`）の中にある。起動のたびに、DB が無ければ作ってからマイグレーションを流す
- dev で作った利用者・ジョブ・画像は、local や container には出ない。管理者の登録も、起動方法ごとに行う
- 置き場所は `.config/config.<env>.json` の `db.name` と `data.dir` で変えられる（`.config/README.md`）。変えるときは必ず組で変える
- `.env` に `DATABASE_URL`・`DB_NAME`・`DATA_DIR` を書くと、どの起動方法でも同じ値になり、分け方が効かなくなる

#### 以前の配置のデータを移す

#59 より前は、どの起動方法も DB `atelier` を使っていた。画像は、dev・local が `data/` の直下に、container がボリューム `atelier-data` に置いていた。

以前のデータが残っていると、起動のときに次の案内が出る。
- DB を新しく作ったときに、`atelier` に利用者が残っていれば案内が出る
- `data/` の直下に `images/` などが残っていれば案内が出る

続けて使うときは、起動方法を 1 つ選び、その名前に移す。以前の DB には両方の起動方法で作ったものが混ざっている。そのため、選ばなかった起動方法で作った画像は、移したあとも一覧に出て開けない。

```bash
# サーバーを止めてから。db だけ起こす
docker compose --profile db up -d --wait db

# DB の名前を変える（local として使う例）。atelier_local は新しく作られているので、中身が空なら先に消す
docker compose --profile db exec -T db psql -U atelier -d postgres \
  -c 'DROP DATABASE IF EXISTS atelier_local' \
  -c 'ALTER DATABASE atelier RENAME TO atelier_local'

# 画像を移す（dev・local のとき。ある分だけ）
mkdir -p data/local
for d in images thumbs uploads marks; do [ -d data/$d ] && mv data/$d data/local/; done
```

- container として使うときは、`atelier_local` を `atelier_container` に読み替える。画像はボリューム `atelier-data` にあるので、そのままでよい
- `DROP DATABASE` は元に戻せない。`atelier_local` を使い始めていたら消さずに、先にバックアップを取る（README の「データの場所とバックアップ」）

要らないときは消す。画像も一緒に消す。

```bash
docker compose --profile db exec -T db psql -U atelier -d postgres -c 'DROP DATABASE atelier WITH (FORCE)'
rm -rf data/images data/thumbs data/uploads data/marks
```

DB `atelier` は compose の db を初めて起こしたときに必ず作られる。中身が空なら、残っていても構わない。

#### clone のディレクトリ名を変えたとき

compose のプロジェクト名は、指定しなければ clone のディレクトリ名になる。ボリュームの本当の名前はプロジェクト名が頭に付いたもの
（`atelier-with-qwen_atelier-db` など）なので、ディレクトリ名を変えると、別の空のボリュームで DB を作り直し、それまでの利用者・ジョブ・画像の一覧が見えなくなる
（消えてはいない）。リポジトリ名を `Atelier-with-Qwen` から `Atelier` に変えたとき（#93）に、clone のディレクトリも改名するなら、次のようにする。

```bash
docker compose ls                                   # 今のプロジェクト名（例: atelier-with-qwen）
mv ../Atelier-with-Qwen ../Atelier && cd ../Atelier
echo 'COMPOSE_PROJECT_NAME=atelier-with-qwen' >> .env   # 今のボリュームを使い続ける
```

- `.venv`（ルートと `apps/api/`）の中のスクリプトは、旧ディレクトリの絶対パスで書かれているので動かなくなる。`scripts/setup.sh --recreate` で作り直す
  （`apps/api/.venv` は消せば `uv` が作り直す）
- サービスにしている（`scripts/service.sh`）なら、止めてから改名し、`COMPOSE_PROJECT_NAME=atelier-with-qwen scripts/service.sh install --now` で入れ直す
  （unit が旧ディレクトリの絶対パスを指しているため。install のときの環境変数も、前と同じものを付ける）

### Web アプリがうまく動かないとき

- **`ポート 3000（web）は使われています` で止まる** → ほかの端末（別の worktree など）で動いているか、前の起動が残っている。
  `ss -ltnp 'sport = :3000'` で持ち主を確かめ、止めるか `FRONTEND_PORT` で別のポートにする（8000 なら `API_PORT`）。
  PostgreSQL の 5432 が埋まっているときは `docker compose` が `port is already allocated`（または `address already in use`）で止まるので、`DB_PORT` を変える
- **ヘッダーが「停止中」、生成のジョブが「サーバー停止」で失敗する** → vLLM が動いていない。dev・local は起動時に
  `vLLM（http://127.0.0.1:8091）は動いていません` と出す。ホストで `./setup.sh --background` を実行し、`curl -s http://127.0.0.1:8091/health` が 200 になってから、
  「ジョブ」の「やり直す」で送り直す（Web アプリを起動し直す必要はない）。container では `docker compose --profile all logs vllm` を見る。
  読み込みに数分かかり、その間は「読み込み中」になる
- **ログイン・生成・削除など、送る操作だけが失敗する（403 `origin_not_allowed`）** → 開いている URL のオリジンが `ALLOWED_ORIGINS` に無い。
  ブラウザの開発者ツールで応答が `{"error": {"kind": "origin_not_allowed", ...}}` なら、[LAN の別の端末から開く](#lan-の別の端末から開く) のとおり足して起動し直す。
  起動時に出る `LAN から:` の URL で開けば当たらない。curl で API を試すときは `-H 'Origin: http://localhost:3000'` を付ける
- **ジョブの進み具合が 5 秒おきにしか進まない** → 進み具合を送る SSE（`/api/jobs/events`）が、途中の中継で止められている。
  画面は 8 秒何も届かなければ 5 秒ごとの読み直しに切り替え、30 秒ごとに SSE をつなぎ直すので、遅れるだけで結果は失わない。
  Web アプリの前に nginx などを置いているなら、`/api/jobs/events` のバッファリングと圧縮を切る（nginx なら `proxy_buffering off;` と `gzip off;`）。
  Backend は `Cache-Control: no-transform` と `X-Accel-Buffering: no` を付けて返している。開発者ツールの Network で `events` の応答に `queue` のイベントが流れていれば、SSE は届いている
- **メールアドレスとパスワードでログインできない** → 利用者がいないか、パスワードが違う（どちらかは画面に出さない）。
  `pnpm user:create --email <メール> --update` でパスワードを上書きできる。15 分に 10 回失敗すると、正しいパスワードでもしばらく入れない
- **GitHub のログインがうまくいかない** → [GitHub でのログイン](github-auth-login.md#うまく動かないとき)
- **Backend が `SESSION_SECRET は 32 バイト以上にしてください` で起動しない** → `openssl rand -hex 32` の値に替える
- **`DB_PASSWORD` を変えたら DB につながらない** → PostgreSQL のパスワードは、ボリュームを最初に作ったときの値のまま。元に戻すか、
  データが要らなければ `docker compose --profile all down -v` でボリュームを消して作り直す（元に戻せない。先に [データの置き場所](#起動方法ごとのデータ) を確かめてバックアップする）

## うまく動かないとき

- **「GPU デバイスが検出できませんでした」で止まる** → メッセージに原因が出る。nvidia-smi が無い（ドライバ未導入）、
  ドライバと通信できない（読み込まれていない・更新後に再起動していない）、GPU が 1 枚も見えない、`CUDA_VISIBLE_DEVICES` に当てはまる GPU が無い、の 4 通り
- **「この端末に収まる組み合わせがありません」で止まる** → VRAM がおよそ 8 GB 未満か、RAM が足りない（te-layer で約 24 GiB、full-layer で約 31 GiB が目安）。
  `python3 scripts/autoconfig.py` で各組み合わせの見積もりを確かめる
- **「GPU 0 をほかのプロセスが使っています」で止まる** → 見積もりは GPU の総容量で選ぶので、ほかのプロセスが VRAM を使っていると
  ロード中に足りなくなる。`setup.sh`・`serve.sh`（サービスも）は、起動の前に使っているプロセスの PID・名前・VRAM を出して止まる。
  そのプロセスを止めるか、`--gpu 1` で空いている GPU を選ぶ（[GPU が複数あるとき](#gpu-が複数あるとき)）。
  「前回起動したこのリポジトリの vLLM」と出たら、前に起動したサーバーが残っている。表示される `kill` か `scripts/service.sh stop vllm` で止める。
  それでも動かすときは `--allow-busy-gpu`（環境変数 `ATELIER_ALLOW_BUSY_GPU=1`）。空きに合わせて小さい組を選び直すことはしない
  （ほかのプロセスの使用量は後から増えうるため）
- **起動中に `CUDA out of memory`** → ほかのプロセスが GPU を使っているか、見積もりより大きい画像を作ろうとしている。
  `nvidia-smi` で空きを確かめ、必要なら `QWEN_QUANT` で一段小さい量子化を指定する
- **`Following weights were not initialized from checkpoint`、full-layer で `misaligned address`、または Q5_K_M・Q4_K_M で
  `Split sizes add up to 12288`** → `plugin/` が入っていない。`scripts/setup.sh` をもう一度流す
- **「GGUF がキャッシュにありません」・`LocalEntryNotFoundError`** → 使う量子化のファイル（またはベースモデル）を取得していない。
  `scripts/download.sh` を流す（量子化を固定しているなら同じ `QWEN_QUANT` を付ける）
- **`cli.py` が「サーバーに接続できません」で終わる** → `scripts/serve.sh` がまだロード中か、起動していない。`/health` が 200 になるまで待つ。
  旧 UI では、画面上部の状態が 🟢 になるまで待つ（🔴 ならログの末尾に原因が出る）
- **`download.sh` が `404 Client Error` / `Entry Not Found` で止まる** → 配布元がリビジョン `7959e65` を消した可能性がある。
  取得済みのファイルはキャッシュに残っていれば使える
- **`setup.sh` が「torch から GPU が見えません」で止まる** → ドライバとビルドの組み合わせが合っていない。`--detect` の結果を見て、
  必要なら `--variant` で指定し直す

ここにない問題は issue で報告する。テンプレート（Bug report・Installation など）を選ぶと、必要な項目が出る。
環境の欄には `scripts/collect_env.sh` の出力を貼る。OS・GPU・ドライバ・パッケージの版・コミット・`autoconfig.py` の選択結果をまとめて出す
（`.venv` を作る前でも動く。ホスト名は出さず、ホームディレクトリは `~` に置き換える）。

## 長いジョブを systemd で動かす（任意）

GNOME などのデスクトップ環境では、メモリが逼迫すると systemd-oomd がデスクトップのセッションごとプロセスを止めることがある。
`scripts/run_job.sh` は、ジョブを `sudo systemd-run` でログインセッションの外に起動し、メモリ上限（`MemoryHigh=44G`・`MemoryMax=48G`）を付ける。
上限値は RAM 64 GB の環境に合わせてある。既定の full-layer はプロセスと共有メモリで約 30 GiB 使い、32G 程度の上限では余裕が少ない（32G では te-layer の Q8_0 でもスワップに入って遅くなった）。環境変数 `MEM_HIGH`・`MEM_MAX`・`MEM_SWAP_MAX`（既定は `infinity`。`0` にするとスワップを使わず、上限を超えたら止められる）で変えられる。モデル・量子化・オフロード方式、参考画像の K/V の持ち方、text encoder の GGUF は `QWEN_MODEL`・`QWEN_QUANT`・`QWEN_OFFLOAD`・`QWEN_PREFIX_KV`・`QWEN_TE_GGUF` を付ければジョブへ渡す（ほかの環境変数は `HOME`・`PATH` だけ渡す。ジョブには `HF_HUB_OFFLINE=1` を付けるが、`./setup.sh` は取得の段だけ外す）。sudo の権限が要る。

```bash
scripts/run_job.sh qwen-serve scripts/serve.sh 8091   # 既定の Q5_K_M・full-layer。ログは logs/qwen-serve-<日時>.log
scripts/run_job.sh qwen-serve ./setup.sh --yes        # 構築・取得からまとめて（--background は付けない。ジョブが終わると裏のサーバーも止められるため）
QWEN_OFFLOAD=te-layer QWEN_QUANT=Q8_0 scripts/run_job.sh qwen-serve scripts/serve.sh 8091   # text-to-image だけで速さを優先するとき
QWEN_PREFIX_KV=fp8 scripts/run_job.sh qwen-serve scripts/serve.sh 8091   # 参考画像を 3 枚使うとき
sudo systemctl stop qwen-serve                        # 止める
```

## GPU が複数あるとき

サーバー（`scripts/serve.sh`）は 1 枚の GPU で動かす。使う GPU は `setup.sh` の `--gpu`（環境変数 `ATELIER_GPU`）で選ぶ（既定は 0 番）。
番号は `nvidia-smi` の番号で、見積もり（`scripts/autoconfig.py`）・使っているプロセスの確認・`serve.sh` の起動が同じ GPU を指す。
見積もりも 1 枚分で、GPU が 2 枚以上見えているときはその旨を表示する。使っている GPU の番号は、起動時の `[serve] gpu=` と `logs/server.json` の `gpu` に残る。

```bash
./setup.sh --gpu 1                                   # 1 番の GPU で動かす
scripts/service.sh install vllm --gpu 1 --now        # サービスにするときも同じ（unit に CUDA_VISIBLE_DEVICES=1 を書く）
CUDA_VISIBLE_DEVICES=1 scripts/serve.sh 8091         # serve.sh を直接起動するときは CUDA_VISIBLE_DEVICES で選ぶ
```

`--gpu` は `CUDA_VISIBLE_DEVICES` に渡す。あわせて `CUDA_DEVICE_ORDER=PCI_BUS_ID` にして、CUDA の番号を `nvidia-smi` の番号にそろえる
（CUDA の既定は速い GPU から数えるので、種類の違う GPU が混ざると番号がずれる）。`serve.sh` も、指定が無ければ `PCI_BUS_ID` にする。
使う GPU をほかのプロセスが使っていれば、起動の前に止まる（[うまく動かないとき](#うまく動かないとき)）。

vLLM-Omni には複数枚で 1 枚の画像を分担する並列化がある。`QWEN_SERVE_ARGS` に書けば `serve.sh` が vLLM に渡す（`run_job.sh`・`service.sh` も引き継ぐ）。

| 並列化 | 引数 | 中身 |
|---|---|---|
| 系列並列（Ulysses） | `--usp 2` | 画像のトークンを GPU で分けて計算する。重みは各 GPU が全部持つ |
| 系列並列（Ring） | `--ring 2` | 同上で、通信の仕方が違う |
| テンソル並列 | `--tensor-parallel-size 2` | DiT の重みを GPU で分けて持つ |
| CFG 並列 | `--cfg-parallel-size 2` | CFG（> 1.0）の 2 回の計算を GPU で分ける。Turbo 版の既定（CFG 1.0）では効かない |

RTX 3060 12 GB×2・Core i5-11400F・RAM 46.9 GiB の端末で試した結果（2026-11-10、Turbo 版・Q8_0・1024×1024）:

| 構成 | 結果 |
|---|---|
| 1 枚・full-layer（並列化なし） | text-to-image 26.4 秒、参考画像 1 枚 33.0 秒。VRAM 6.4 GiB（参考画像ありで 8.3 GiB）、RAM 31 GiB |
| `--usp 2`・full-layer | 600 秒たってもロードが終わらない。worker 2 つがそれぞれ 22 GiB ほど RAM を使い、メモリの上限（MemoryHigh 44G・MemoryMax 46G）で詰まった |
| `--usp 2`・full-layer・DiT を分けて持つ（`weight_transfer: allgather`） | 同上。text encoder は `allgather` にできず（vLLM-Omni が拒む）、worker ごとに持つため |
| `--tensor-parallel-size 2`・te-layer | 同上（text encoder を worker ごとに持つ） |

- **2 枚での並列化は、worker ごとに text encoder（BF16 で約 17.5 GB）を RAM に持つので、RAM を 1 枚のときの約 2 倍使う。** RAM 48 GB 級の端末では収まらない。
  この端末では 1 枚で動かし、もう 1 枚はほかの用途に空けておくのがよい
- 並列化の効き目は測れていない。RTX 3060 は 1 ステップの計算に 2.4 秒かかる（転送ではなく計算で決まる）ので、`--usp 2` が動けば速くなる見込みがある（推測）。
  1 枚のときの RAM（31 GiB）の 2 倍より RAM が多い端末なら収まる見込みだが、試していない（推測）
- 試すときの例（DiT の重みを 2 枚で分けて持ち、RAM を少し減らす）:

```bash
CUDA_VISIBLE_DEVICES=0,1 QWEN_OFFLOAD=full-layer \
QWEN_SERVE_ARGS='--usp 2 --diffusion-offload-config {"mode":"layer","components":["dit","text_encoder"],"layer_options":{"dit":{"weight_transfer":"allgather"},"text_encoder":{"weight_transfer":"rank-local"}}}' \
scripts/run_job.sh qwen-serve scripts/serve.sh 8091
```

`QWEN_SERVE_ARGS` は空白で区切って渡すので、JSON の中に空白を入れない。あとから書いた `--diffusion-offload-config` が、`serve.sh` の決めたもの（`QWEN_OFFLOAD`）に代わる。

## 起動時に自動で起動する

Linux では、`scripts/service.sh` で vLLM と Web アプリを systemd のサービスにできる（任意）。
停電などで PC が再起動しても、ログインを待たずに起動し、落ちたときも起こし直す。sudo の権限が要る。

| サービス | 中身 |
|---|---|
| `atelier-vllm.service` | `scripts/serve.sh 8091`（vLLM。GPU を使う）。メモリ上限は `run_job.sh` と同じ（`MemoryHigh=44G`・`MemoryMax=48G`） |
| `atelier-web.service` | `pnpm start:local --keep-db` と同じ。db のコンテナを起こし、`next build` してから api と web を起こす |

```bash
./setup.sh --no-serve                  # 先に .venv とモデルを用意する（済んでいれば要らない）
scripts/service.sh install --now       # unit を書き、起動時に起こすよう登録して、今すぐ起こす
scripts/service.sh install vllm        # vLLM だけ（web だけなら web）。--now を付けなければ次の起動から
scripts/service.sh status              # 状態を見る
scripts/service.sh logs vllm           # ログを追う（web も同じ。journalctl -u atelier-vllm -f と同じ）
scripts/service.sh restart web         # コードを更新したあと（起動のたびに build するので、これで反映される）
scripts/service.sh stop                # 止める（起動時の自動起動は残る）
scripts/service.sh uninstall           # 止めて、unit を消す
```

- unit は `/etc/systemd/system` に置き、`install` を流した利用者の権限で動かす。ログインセッションの外で動くので、デスクトップの systemd-oomd に巻き込まれない（前節）
- `install` は、その利用者の linger（`loginctl enable-linger`）も有効にする。systemd-logind は既定（`RemoveIPC=yes`）で、利用者の最後のログインが終わるとその利用者の共有メモリを消す。
  サービスも同じ利用者で動くので、linger が無いと ssh を抜けたときなどに vLLM の worker 間の共有メモリが消え、起動に失敗する（GPU 2 枚の端末で確認）
- `install` を流したときのリポジトリの場所、`PATH`（node・pnpm・uv の場所）、`HOME` を unit に書き込む。リポジトリを動かしたとき、node を入れ替えたときは `install` し直す
- vLLM の構成（`QWEN_MODEL`・`QWEN_QUANT`・`QWEN_OFFLOAD`・`QWEN_PREFIX_KV`・`HOST`）、メモリ上限（`MEM_HIGH`・`MEM_MAX`・`MEM_SWAP_MAX`）、
  Web のポートなど（`FRONTEND_PORT`・`API_PORT`・`DB_PORT`・`VLLM_URL`）は、`install` のときに環境変数で付ければ unit に書き写す
  （例: `QWEN_OFFLOAD=te-layer scripts/service.sh install vllm`）。`.config/` と `.env` は起動のたびに読む。vLLM のポートは `--port`
- `./setup.sh --background` や `pnpm start:local`・`start:dev` を同じポートで動かしていると、サービスはポートが埋まっていて起動できない。先に止める。
  起動に失敗し続けると、10 分に 5 回で起こし直すのをやめる（`scripts/service.sh status` で理由を見る）
- db のコンテナは、サービスを止めても止めない（`start:dev` と共有しているため）。compose の `restart: unless-stopped` により、Docker が起動時に戻す
- 書き込む unit の中身は `scripts/service.sh print` で確かめられる（何も変えない）
- `pnpm start:container` で動かすときは、このスクリプトは使わない。`pnpm start:container -- -d` で裏で起こしておけば、各コンテナの `restart: unless-stopped` により Docker が起動時に戻す（Docker のサービスが有効なとき）

## ディレクトリ構成

```
.
├── setup.sh            # 入口。.venv の構築 → モデルの選択 → 取得 → サーバーの起動を 1 回で行う
├── scripts/
│   ├── setup.sh        # .venv の構築（ドライバに合うビルドを選ぶ。./setup.sh の 1 段目）
│   ├── autoconfig.py   # CPU・RAM・VRAM の検出と、量子化・オフロード方式の自動選択
│   ├── collect_env.sh  # issue に貼る環境情報の収集
│   ├── download.sh     # HF キャッシュへの取得と SHA256 照合
│   ├── serve.sh        # OpenAI 互換サーバー
│   ├── cli.py          # 対話 CLI・非対話の連続生成
│   ├── describe.py     # 画像の説明文を作る CLI（/v1/images/describe）
│   ├── translate.py    # プロンプトを日本語↔英語に翻訳する CLI（/v1/text/translate）
│   ├── imageedit.py    # 編集で送る画像（印）とプロンプトを作る。apps/api とテストの比較の基準
│   ├── imagegen.py     # cli.py・describe.py・translate.py が共有する API 呼び出し・保存処理
│   ├── request.py      # API へ 1 回だけ送るクライアント
│   ├── generate.py     # オフライン生成
│   ├── run_job.sh      # systemd-run でメモリ上限を付けて起動（任意）
│   ├── service.sh      # vLLM と Web アプリを systemd のサービスにする（起動時に自動で起動。任意）
│   ├── config.mjs      # .config/ と .env を読んで、Web アプリの起動の環境変数に展開する
│   └── dev.mjs / local.mjs / container.mjs # pnpm start:dev / start:local / start:container の中身（共通部品は proc.mjs）
├── apps/
│   ├── web/            # Web アプリの画面（Next.js。apps/web/README.md）
│   └── api/            # Web アプリの Backend（FastAPI・Alembic。apps/api/README.md）
├── packages/qwen_image_core/ # scripts/ と apps/api が共用する画像の前処理・プロンプトの組み立て
├── docker/             # Web アプリのイメージ（Dockerfile.db / api / web / vllm）と compose の上書き（docker/README.md）
├── compose.yaml        # db・vllm・api・web のサービス（profile: db / app / all）
├── .config/            # 起動の設定（ポート・vLLM の URL。.config/README.md）
├── .env.example        # .env（秘密。git 追跡外）の見本
├── package.json        # pnpm start:* の入口（依存は apps/web だけが持つ）
├── .github/ISSUE_TEMPLATE/ # issue のテンプレート（vLLM の構成に準拠）
├── bench/              # ベンチマーク（bench/README.md）
│   ├── run.sh          # 計測の入口。--mode の予算で選ぶ DiT × TE の組み合わせを測る（#106）
│   ├── models.sh       # 計測に使うモデルの用意（HDD への取得・HDD からのコピー）
│   ├── collect_env.sh  # 計測結果と一緒に残す環境情報（JSON）。issue 用は scripts/collect_env.sh
│   ├── plan.py / measure.py / score.py / report.py # 組み合わせの決定・計測・集計・doc/benchmarks.md の生成
│   ├── assets/         # 計測に使う参考画像
│   ├── results/        # 端末ごとの結果（<端末名>-<日付>/）
│   ├── archive/        # bench/ を作る前の記録
│   ├── turbo_compare/  # UC 版と Turbo 版の比較（doc/turbo-compare.md）
│   └── quant_bench/    # 参考画像ありの量子化×オフロードの比較（doc/how-it-works.md）
├── plugin/             # vLLM-Omni 向けパッチ（vllm.general_plugins）
├── doc/                # 詳しい文書
├── prompts/sample.txt  # generate.py 用のプロンプト例（1 行 1 プロンプト）
├── requirements.txt    # 端末に依存しないパッケージ
├── outputs/            # CLI・旧 UI の生成物（git 追跡外）
├── data/               # Web アプリの画像の実体。起動方法ごとに data/dev/・data/local/（git 追跡外）
└── logs/               # run_job.sh のログ（git 追跡外）
```
