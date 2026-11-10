# Atelier-with-Qwen

A dedicated image-processing repository for image generation, image editing, captioning, and prompt translation using Qwen-Image.

> [!IMPORTANT]
> **ライセンスは 2 つある。** このリポジトリのコードは [Apache License 2.0](LICENSE)。モデル（Qwen-Image-2.1・Turbo・GGUF 版）は
> [Qwen Research License](https://huggingface.co/Qwen/Qwen-Image-2.1-Turbo/blob/main/LICENSE) で、**非商用（研究・評価目的）に限る**。
> モデルで作った生成物（生成画像・編集画像・画像の説明文・プロンプトの訳文）も、商用目的では作れない・使えない。詳しくは [LICENSE-MODEL.md](LICENSE-MODEL.md)。

画像生成モデル Qwen-Image-2.1 の GGUF 版を、NVIDIA GPU 1 枚で vLLM-Omni 0.32.0 に載せて動かすための環境一式。
OpenAI 互換 API・対話 CLI・Web アプリ・バッチ生成のスクリプトを含む。同じサーバーで画像の説明文（image-to-text）、生成した画像の編集、プロンプトの翻訳（日本語↔英語）もできる（サーバーの再起動は要らない）。
Web アプリ（Next.js ＋ FastAPI ＋ PostgreSQL。[下記](#web-アプリnextjs--fastapi--postgresql)）は、LAN の中で複数人がログインして使う前提で、待ち行列とライブラリを持つ。
以前の Gradio の Web UI（`scripts/webui.py`）も「旧 UI」として残している。

DiT の GGUF は、既定で Turbo 版（`abenzerps/Qwen-Image-2.1-Turbo-Quantized` のリビジョン `24d33dd`）を使う（2026-11-08 から）。
少ないステップ向けに調整された版で、8 ステップ・CFG 1.0 で仕上がる（text-to-image・1024×1024・Q8_0 で 1 枚 13 秒）。
CLI・旧 UI のステップ数と CFG の既定値もこれに合わせてある。
以前の既定だった UC 版（`abenzerps/Qwen-Image-2.1-Uncensored-Quantized` のリビジョン `7959e65`。50 ステップ・CFG 4.0 向け）は、
`QWEN_MODEL=uc ./setup.sh`（または `QWEN_MODEL=uc scripts/serve.sh`）で選べる。2 つの違いは [UC 版と Turbo 版の比較](doc/turbo-compare.md) を参照。

既定では、量子化 Q5_K_M と、DiT と text encoder を 1 層ずつ CPU から GPU へ送るオフロード（full-layer）で起動する。
参考画像からの生成を VRAM 16 GB で動かすための選択で、UC 版・参考画像あり・CFG 4.0・1184×896・50 ステップで 1 枚 135 秒、
VRAM のピークは 11,151 MiB だった（RTX 4090 Laptop）。この組み合わせが収まらない端末では、CPU・RAM・VRAM から
収まる量子化とオフロード方式を自動で選ぶ。text-to-image だけなら、`QWEN_QUANT=Q8_0 QWEN_OFFLOAD=te-layer` のほうが速い
（UC 版・1024×1024・50 ステップで 1 枚 83〜123 秒）。
vLLM-Omni 0.32.0 のままではこの構成で動かないので、`plugin/` のパッチで補っている。
GGUF の配布元は 2026-11-04 に Turbo 版へ改名・差し替えされたため、どちらの版もリビジョンに固定して取得し、
サーバーにはキャッシュ内のパスを渡している（#5・#6）。

> [!WARNING]
> モデルのライセンスは Qwen Research License で、商用利用には制限がある。また、この GGUF 版は安全チェッカーと
> コンテンツフィルタを外した版で、プロンプトどおりに何でも生成する。生成物の責任は利用者が負う。
> 実在の人物や他者の著作物に関わる生成、住んでいる国・地域の法令に触れうる生成はしないこと。

## 動作要件

- Linux（x86_64 / aarch64、glibc 2.28 以上）、[uv](https://docs.astral.sh/uv/)
- NVIDIA GPU（compute capability 8.0 以上、VRAM 8 GB 以上）と、対応 CUDA 12.0 以上のドライバ。CUDA Toolkit は不要
- RAM 32 GB 以上、ディスク 31〜41 GB（モデル 22〜32 GB と `.venv` 約 9 GB。量子化によって変わる）

## クイックスタート

```bash
git clone <このリポジトリ> Atelier-with-Qwen && cd Atelier-with-Qwen
./setup.sh      # .venv の構築 → 端末に合うモデルの選択 → 取得（約 22〜32 GB。容量を出して確認する）→ サーバーの起動
```

`./setup.sh` は 1 回で、ドライバに合う vLLM・PyTorch の `.venv` への導入、端末の VRAM・RAM に合う量子化・オフロード方式の選択、
そのモデルの取得、サーバーの起動（ロードに約 50 秒）まで進める。サーバーはこの端末で動き続け、Ctrl-C で止まる。
2 回目以降は、`.venv` の作り直しもダウンロードもせずにサーバーを起動する。
裏で起動したいときは `--background`、取得の確認を省くときは `--yes`、途中まで（取得まで）なら `--no-serve`。
選ばれる組み合わせだけを見るときは `./setup.sh --detect`（[詳しく](doc/setup.md#setupsh-で導入から起動までまとめて行う)）。

別のターミナルで画像を作る。

```bash
.venv/bin/python scripts/cli.py "A ceramic teapot on a wooden table" -n 2
# -> outputs/<日時>_cli/001_seed<シード>.png, 002_seed<シード>.png
```

参考画像を渡すと、参考画像とプロンプトから画像を作る（`--image` は最大 4 回。Web アプリと旧 UI にも入力欄がある）。
既定の Q5_K_M・full-layer のサーバーならそのまま使える（[使い方](doc/usage.md#参考画像から生成する)）。

```bash
.venv/bin/python scripts/cli.py --image photo.png "Turn this into a snowy winter scene at night" --negative-prompt " "
```

同じサーバーのまま、画像の説明文も作れる（image-to-text。text encoder の Qwen3-VL を使い回すので読み込み直しは要らないが、
既定の構成で 1 秒に 3 トークンほどと遅い。[使い方](doc/usage.md#画像の説明文を作るimage-to-text)）。

```bash
.venv/bin/python scripts/describe.py photo.png -p "この画像を詳しく説明してください。"
```

ブラウザから使うときは、[Web アプリ](#web-アプリnextjs--fastapi--postgresql)を使う。以下は旧 UI（Gradio）の使い方で、Web アプリが機能をそろえるまで残す。
旧 UI は、サーバーとは別に立ち上げ、起動時に出る `http://<この端末の IP>:7860` を開く。同じ LAN の別の PC からも開ける。
日本語のプロンプトは「英語に翻訳」ボタン（CLI は `scripts/translate.py`）で英語にすると、指示に従いやすくなる（[使い方](doc/usage.md#プロンプトを翻訳する日本語英語)）。
生成した画像は、旧 UI の「編集」タブで指示どおりに直せる。編集する場所は、画像の上に赤いブラシで囲んで指定できる（[使い方](doc/usage.md#生成した画像を編集する編集タブ)）。
旧 UI はサーバーを起動・停止しない（画面上部にサーバーの状態とモデル・量子化を出すだけ）。サーバーは `./setup.sh` か `scripts/serve.sh` で起動する。
UI には既定で認証がないので、ほかの人もいるネットワークでは `--auth-file` でログインを付ける
（この端末だけで使うなら `--host 127.0.0.1`。[詳しく](doc/usage.md#別のマシン同じ-lanから使う)）。

```bash
.venv/bin/python scripts/webui.py
```

デスクトップ環境（GNOME など）で使うときは、メモリ上限を付けてログインセッションの外で起動する。
メモリが逼迫したときに、systemd-oomd がデスクトップごと止めるのを避けるため（[詳しく](doc/setup.md#長いジョブを-systemd-で動かす任意)）。
sudo の権限が要る。

```bash
scripts/run_job.sh qwen-serve ./setup.sh --yes    # サーバー（上限は MemoryHigh 44G・MemoryMax 48G）。--background は付けない
scripts/run_job.sh qwen-webui .venv/bin/python scripts/webui.py
sudo systemctl stop qwen-serve qwen-webui        # 止める
```

GPU やドライバが見つからない端末、収まる組み合わせが無い端末では、原因を表示して止まる。

## Web アプリ（Next.js ＋ FastAPI ＋ PostgreSQL）

ブラウザ（PC・スマートフォン）から、生成・編集・画像の説明・ジョブの待ち行列・ライブラリを使う。GitHub（またはパスワード）でログインし、
ジョブは 1 件ずつ順番に vLLM へ送る。画像とプロンプトは利用者ごとに残り、ほかの人からは見えない。
構成は [アプリケーション化の設計](doc/design/app-architecture.md)、画面ごとの使い方は [使い方](doc/usage.md#web-アプリ)。

```
ブラウザ ─ http://<host>:3000 ─ apps/web（Next.js）─ /api/* を中継 ─ apps/api（FastAPI）─┬─ PostgreSQL（コンテナ）
                                                                                      ├─ data/（画像の実体）
                                                                                      └─ vLLM-Omni（:8091）
```

### 起動の 3 通り

| | `pnpm start:dev` | `pnpm start:local` | `pnpm start:container` |
|---|---|---|---|
| 向いている場面 | 開発（保存すると画面と API が読み直される） | この端末で普段使う | web・api・vLLM もコンテナで動かす（ホストに uv と vLLM の起動は要らない） |
| web（Next.js、3000） | ホストで `next dev` | ホストで build してから `next start` | コンテナ |
| api（FastAPI、8000） | ホストで `uvicorn --reload` | ホストで `uvicorn` | コンテナ |
| db（PostgreSQL 17、5432） | コンテナ | コンテナ | コンテナ |
| vLLM（8091） | ホストで `./setup.sh --background`（**自分で起動する**） | 同左 | コンテナ（GPU）。`--no-vllm` ならホストの vLLM を使う |
| ホストへ出すポート | 3000（画面）・8000 と 5432（この端末の中だけ） | 同左 | 3000（画面）だけ |
| 開く URL | `http://localhost:3000`（LAN からは `http://<この端末の IP>:3000`） | 同左 | 同左 |

- どれも Ctrl-C で止まる。db は止めるだけで、データは残る
- dev と local は、ポート（3000・8000）が使われていれば起動せずに止まる。ほかの端末のサーバーは潰さない
- dev と local は vLLM を起こさない。動いていなければ案内を出し、画面と DB だけで起動する（その間の生成のジョブは失敗する）
- container の vLLM はホストの vLLM と同じ GPU を使う。ホストで `./setup.sh --background` の vLLM が動いているなら、先に止めるか、`pnpm start:container --no-vllm` でそちらにつなぐ
- `--keep-db`（dev・local。db を止めない）・`--no-build`（local。前回の build を使う）・`--no-vllm`（container。ホストの vLLM を使う）を後ろに付けられる（[詳しく](doc/setup.md#起動のオプション)）
- 設定（ポート・vLLM の URL）は [`.config/`](.config/README.md)、秘密は `.env`

### 前提

| 道具 | dev | local | container | 備考 |
|---|---|---|---|---|
| Node 24 ＋ pnpm 11 | 要る | 要る | 要る | 起動スクリプトが Node で書かれている。pnpm は `corepack enable pnpm` で入る |
| [uv](https://docs.astral.sh/uv/) | 要る | 要る | — | Backend（`apps/api`）の仮想環境。vLLM の `.venv` とは別 |
| Docker ＋ Compose v2 | 要る | 要る | 要る | dev・local でも PostgreSQL はコンテナで起こす |
| NVIDIA Container Toolkit | — | — | 要る | vLLM のコンテナに GPU を渡す |
| モデル（HF キャッシュ） | 要る | 要る | 要る | 先に `./setup.sh --no-serve` で取得しておく |

コンテナの vLLM は HF キャッシュ（`~/.cache/huggingface/hub`）を読み取り専用で使い、モデルを取りに行かない（`HF_HUB_OFFLINE=1`）。
どの起動でも、モデルの取得はホストの `./setup.sh --no-serve` で先に済ませる。

### 手順

```bash
./setup.sh --no-serve            # .venv の構築とモデルの取得（初回だけ。サーバーは起動しない）
pnpm install                     # apps/web の依存（container だけなら不要）
cp .env.example .env             # 秘密を書く（下記）

# dev / local: vLLM はホストで起動する（GPU を使う。読み込みに約 1 分）
./setup.sh --background
pnpm start:dev                   # または pnpm start:local

# container: vLLM もコンテナで起こす（初回はイメージの build に時間がかかる）
pnpm start:container
```

### `.env` の書き方

`.env` は git 追跡外。実行時の環境変数がこのファイルより優先される。

| 変数 | 書くこと |
|---|---|
| `SESSION_SECRET` | Cookie の署名鍵。32 バイト以上。`openssl rand -hex 32` の出力を貼る |
| `GITHUB_CLIENT_ID` / `GITHUB_CLIENT_SECRET` | GitHub の OAuth App の値。開発用と本番用で別の App を作る（[作り方](doc/setup.md#github-の-oauth-app-を作る)） |
| `ADMIN_GITHUB_LOGIN` | 最初の管理者にする GitHub のユーザー名 |
| `DB_PASSWORD` | PostgreSQL のパスワード（既定 `atelier`。LAN に出すなら変える） |
| `GITHUB_REDIRECT_URL` | 任意。LAN の IP で開くときに、OAuth App のコールバック URL と同じ値にする（[詳しく](doc/setup.md#lan-の別の端末から開く)） |

ほかの変数（`GITHUB_ORG`・`MAIL_PROVIDER`・セッションの長さなど）は [設計の 5.6 節](doc/design/app-architecture.md#56-設定環境変数)。
container だけで使う変数（vLLM のビルドの種類・メモリの上限・HF キャッシュの場所）は [導入](doc/setup.md#container-で動かすとき)。

### 最初の管理者

1. `.env` の `ADMIN_GITHUB_LOGIN` に自分の GitHub のユーザー名を書いて起動する
2. `http://localhost:3000` を開き、「GitHub で続ける」から入って初回登録（表示名の確認とライセンスへの同意）を済ませる。この人が管理者になる
3. 許可一覧が空のうちは、この人しかログインできない。「管理」→「ログインできる人」で、許可一覧に GitHub のユーザー名を足すか、招待リンクを作る

### データの場所とバックアップ

| 場所 | 中身 | dev | local | container |
|---|---|---|---|---|
| 画像 | 画像の実体・縮小版・アップロードした画像・編集の印 | `data/dev/` | `data/local/` | 名前付きボリューム `atelier-data` |
| PostgreSQL | 利用者・セッション・ジョブ・画像の条件・説明文 | DB `atelier_dev` | DB `atelier_local` | DB `atelier_container` |
| `~/.cache/huggingface/hub` | モデル | ← | ← | 読み取り専用で渡す |
| `outputs/` | CLI・旧 UI の生成物（今までどおり） | ← | ← | 使わない |

起動方法ごとに DB と画像の置き場所が分かれている。DB はどれも compose の db（ボリューム `atelier-db`）の中にあり、名前だけが違う。
dev で作った画像は local や container には出ない。行き来しても、画像が一覧に出るのに開けない、ということは起きない。
置き場所は `.config/config.<env>.json` の `db.name` と `data.dir` で変えられる（`.config/README.md`）。

DB と画像は対で使う（DB が画像のパスを持つ）。バックアップは 2 つを同じ時点で取る。生成の途中で取らないよう、ジョブが無いときに行う。
下の例は local。dev なら `atelier_dev` と `data/dev/`、container なら `atelier_container` とボリュームにする。

```bash
mkdir -p backup
# DB（db のコンテナが動いている必要がある。止まっていれば docker compose --profile db up -d --wait db）
docker compose --profile db exec -T db pg_dump -U atelier -Fc atelier_local > backup/atelier_local-$(date +%F).dump

# 画像（dev・local）
tar czf backup/atelier-data-local-$(date +%F).tar.gz data/local/

# 画像（container。ボリュームの中を取り出す）
docker compose --profile all cp api:/data backup/atelier-data-container-$(date +%F)
```

戻すときは、DB に `pg_restore` で入れ、画像を元の場所に置く。

```bash
docker compose --profile db exec -T db pg_restore -U atelier -d atelier_local --clean --if-exists < backup/atelier_local-2026-11-10.dump
tar xzf backup/atelier-data-local-2026-11-10.tar.gz

# 画像（container）。api と web を止めてからボリュームへ戻す。ボリューム名は docker volume ls で確かめる（<ディレクトリ名>_atelier-data）
docker compose --profile all stop api web
docker run --rm -v atelier-with-qwen_atelier-data:/data -v "$PWD/backup/atelier-data-container-2026-11-10:/src:ro" alpine \
  sh -c 'cp -a /src/. /data/ && chown -R 10001:10001 /data'   # 10001 は api のコンテナの利用者
```

`docker compose --profile all down -v` は DB と `atelier-data` のボリュームをどちらも消す（元に戻せない）。DB のボリュームには dev・local・container の 3 つの DB が入っているので、どれも消える。

この配置になる前（#59 より前）のデータを移すときは、`doc/setup.md` の「起動方法ごとのデータ」を見る。

### 旧 UI（Gradio）

`scripts/webui.py` の Gradio の画面は、新しい Web アプリが機能をそろえるまで残す（外すのは別の issue）。ログインは `--auth-file` の 1 人分だけで、
生成物は `outputs/` に置く。Web アプリとはデータを共有しない（ライブラリに `outputs/` は出ない）。使い方は [旧 UI](doc/usage.md#旧-uigradiowebuipy)。

## 文書

- [使い方](doc/usage.md) — API（curl・OpenAI SDK）、対話 CLI、Web アプリ、旧 UI（Gradio）、参考画像からの生成、オフライン生成、パラメータ
- [仕組み](doc/how-it-works.md) — 量子化とオフロード方式の自動選択、パッチの内容、実測、検証の範囲
- [UC 版と Turbo 版の比較](doc/turbo-compare.md) — 同じ条件・プロンプト・シードでの生成物と生成速度の違い（Q8_0）、既定の構成（Turbo 版）での参考画像 1〜3 枚の検証
- [端末ごとの生成速度](doc/benchmarks.md) — 端末ごとに、収まる量子化×オフロード方式をすべて測った生成時間・メモリ・画質（測り方は [bench/README.md](bench/README.md)）
- [新しい端末でベンチマークを測る](doc/benchmark-guide.md) — セットアップから計測・結果の PR までの手順と、sudo が無い・GPU が複数・回線が遅いなど端末ごとの注意
- [導入とトラブル対処](doc/setup.md) — `setup.sh` が選ぶビルド、Web アプリの導入（GitHub の OAuth App・LAN・ポート）、エラーごとの対処、ディレクトリ構成
- [Web UI の機能要件と画面設計](doc/design/ui-requirements.md) — #34 で作り直す Web UI の要件（GitHub ログイン・待ち行列・ライブラリ）と、PC・モバイルの画面モック（[doc/design/mocks/](doc/design/mocks/README.md)）
- [アプリケーション化の設計](doc/design/app-architecture.md) — Next.js・FastAPI・PostgreSQL・vLLM の構成、ジョブの待ち行列、認証、DB、API、3 通りの起動（実装の順番は [実装計画](doc/design/app-implementation-plan.md)）

## ライセンス

| 対象 | ライセンス | 商用利用 |
|---|---|---|
| このリポジトリのコード・文書 | [Apache License 2.0](LICENSE) | できる（Apache-2.0 の条件に従う） |
| モデル（`Qwen/Qwen-Image-2.1`・`Qwen/Qwen-Image-2.1-Turbo`・GGUF 版）と、モデルで作った生成物 | [Qwen Research License](https://huggingface.co/Qwen/Qwen-Image-2.1-Turbo/blob/main/LICENSE) | できない（研究・評価目的に限る） |

モデルの重みは含まない。`download.sh` が各配布元から取得するので、利用者は配布元の条件に従う。
生成物も商用目的では作れない・使えない、というのはこのリポジトリの読み方（生成物を作るにはモデルを使うため）。
要点と注意は [LICENSE-MODEL.md](LICENSE-MODEL.md) にまとめた。商用で使えるかは条文を読み、必要なら専門家に相談する。
