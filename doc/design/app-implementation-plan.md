# アプリケーション化の実装計画（#34）

- 作成日: 2026-11-09
- 設計: [app-architecture.md](app-architecture.md)。画面と機能の要件: [ui-requirements.md](ui-requirements.md)。見た目: [mocks/](mocks/README.md)
- 進め方: Phase ごとに PR を 1 つ（`Refs #34`。最後の PR で `Closes #34`）。各 Phase の「終わったと言える条件」を満たしてから次へ進む

## 0. 作業の前提（このリポジトリと端末の事情）

| 項目 | 内容 |
|---|---|
| 作業場所 | worktree `../Atelier-with-Qwen-app`（ブランチ `feat/app-34`）。本体は `../Atelier-with-Qwen`。`.venv` は本体へのシンボリックリンク（vLLM 用。Backend の環境とは別） |
| vLLM の環境 | `.venv`（vLLM-Omni 0.32.0・PyTorch 2.13 cu130・plugin は editable）。**作り直さない**。`./setup.sh --background` で起動し、`logs/server.json` に構成が出る |
| GPU・RAM | RTX 4090 Laptop 16 GB・RAM 62 GB。既定は Turbo 版・Q5_K_M・full-layer（RAM 約 30 GiB） |
| 長いジョブ | `scripts/run_job.sh <名前> <コマンド>`（sudo systemd-run、メモリ上限 44G/48G）。GPU を使う処理は**黙って始めず**、先に何をするか伝える |
| 利用者のサーバー | 8091 で vLLM が動いていることがある。**テストでは別のポート（8099 など）のモックサーバーに向け**、実機のサーバーを引き継がない・止めない。実モデルで生成するのは利用者に確認してから |
| 共有キャッシュ | `~/.cache/huggingface/hub` はほかのプロジェクトと共有。消すときは対象のリポジトリまでパスを絞る |
| 変えないもの | `scripts/autoconfig.py` の `DEFAULT_MODEL="turbo"`、`plugin/` の動作、`scripts/serve.sh` の既定の待ち受け（`127.0.0.1`。`HOST` 環境変数を足すだけ） |
| 道具 | Node 24・pnpm 11.22・uv 0.12.5・Docker 29・Compose v5.4・NVIDIA Container Toolkit 1.20。PostgreSQL はホストに無い（コンテナで起こす） |
| コミット | 日本語の Conventional Commits（`feat(api): …`）。本文に Phase と `Refs #34`。`git add -A` は使わず、変えたファイルだけ stage。コミットとプルリクエストの末尾の帰属行は、セッションの指示に従う |
| 文書 | 使い方は `doc/usage.md`、導入は `doc/setup.md`、README の 3 通りの起動。設計を変えたら `app-architecture.md` の「決めたこと」に日付つきで足す |

## 1. Phase の一覧

| Phase | 内容 | 主な成果物 | 終わったと言える条件 |
|---|---|---|---|
| 0 | 足場 | `package.json`・`pnpm-workspace.yaml`・`.config/`・`scripts/dev.mjs`・`compose.yaml`（db だけ）・`apps/api`（FastAPI の空）・`apps/web`（Next.js の空）・`docker/Dockerfile.db` | `pnpm start:dev` で db が起き、`GET /api/health` が 200、`http://localhost:3000` に空の画面が出る。`ruff`・`tsc`・`eslint` が通る |
| 1 | 共用コード | `packages/qwen_image_core/`、`scripts/imagegen.py`・`imageedit.py` の置き換え、`requirements.txt` に `-e ./packages/qwen_image_core` | `scripts/` の CLI と Gradio が今までどおり動く（モックサーバーで確認）。移す前後で同じ出力になるテストが通る |
| 2 | DB と認証 | Alembic の初期リビジョン（6 節の表）、GitHub OAuth、パスワード、セッション、許可一覧・招待、初回登録、`/api/me`、管理者の利用者・許可一覧・招待の口。画面は `/login` `/signup` `/invite` `/password/*` `/account` `/admin`（利用者・ログインできる人） | モックの GitHub でログイン → 初回登録 → セッション一覧 → ログアウトが e2e で通る。パスワードの失敗制限・本人確認のやり直しの pytest が通る |
| 3 | ジョブと生成 | `jobs` の実行係、vLLM クライアント、`POST /api/jobs/generate`・`translate`、SSE、`/api/server/status`、画像の保存と縮小版。画面は `/`（生成）と `/jobs`、ヘッダーの状態と待ち行列 | モックの vLLM で、生成 2 枚 → 進み具合が 1 枚ずつ進む → 結果が `data/` と `images` に残る、を e2e で確認。取り消し（待ち・実行中）の pytest が通る。**実機で 1 回**生成できる（利用者に確認してから） |
| 4 | 編集・説明・ライブラリ | `POST /api/jobs/edit`・`describe`、印の合成、系譜、`/api/images`（検索・絞り込み・削除・お気に入り）、画面は `/edit`・`/describe`・`/library`・`/settings` | ライブラリから「この条件で生成画面を開く」「編集」「説明文」が通る。編集の印が `prepare_edit` と同じ結果になるテストが通る |
| 5 | コンテナと local | `docker/Dockerfile.web`・`Dockerfile.api`・`Dockerfile.vllm`、`compose.yaml`（全部）、`scripts/local.mjs`・`container.mjs`、README・`doc/setup.md`・`doc/usage.md` | `pnpm start:local` と `pnpm start:container` のそれぞれでブラウザから生成できる（#34 の完了条件）。README に 3 通りの起動と前提が書かれている |
| 6 | 仕上げ | モバイルの確認（Playwright の 390×844）、アクセシビリティ（axe）、使用量の表示、エラー文言の整理、Gradio を外す issue の起票 | #33 の M1 の表の項目がすべて動く。`Closes #34` |

Phase 2 と 3 は独立しているので、並行してもよい（別の worktree と別のポートで）。

## 2. Phase ごとの手順と注意

### Phase 0: 足場

1. ルートに `package.json`（`start:dev` / `start:local` / `start:container` / `lint` / `typecheck` / `test`）と `pnpm-workspace.yaml`（`apps/web`）。ルートは依存を持たない
2. `.config/config.dev.json`・`config.local.json`・`config.container.json`・`config.example.json`・`README.md`。`scripts/config.mjs` が読んで環境変数に展開する（`FRONTEND_PORT`・`API_PORT`・`DB_PORT`・`VLLM_URL`・`API_ORIGIN`・`ALLOWED_ORIGINS`）。実行時の環境変数が最優先
3. `compose.yaml`: `db`（`docker/Dockerfile.db`。`postgres:17` に `pg_trgm` は同梱なので `CREATE EXTENSION` だけ。ボリューム `atelier-db`。healthcheck は `pg_isready -U atelier`）。`profiles: [db, all]`
4. `apps/api`: `uv init`、`app/main.py`（`/api/health`）、`app/config.py`、`ruff`・`pytest` の設定。`uvicorn app.main:app --port 8000`
5. `apps/web`: `pnpm create next-app`（TypeScript・App Router・ESLint・`src/`）。`next.config.ts` に rewrites。`src/font/` に `mocks/fonts/files/` の WOFF2 を置き、`next/font/local` で読む。`globals.css` に mocks の CSS 変数
6. `scripts/dev.mjs`: db を `docker compose --profile db up -d --wait`、`alembic upgrade head`、api（`uv run uvicorn --reload`）と web（`pnpm --dir apps/web dev`）を spawn。ポートが埋まっていれば中断。vLLM が `ready` でなければ案内を出す（起こさない）
7. `.gitignore` に `data/`・`.env`・`.config/*.local.json`・`apps/web/.next`・`apps/*/node_modules`・`apps/api/.venv` を足す

### Phase 1: 共用コード（qwen_image_core）

1. `packages/qwen_image_core/pyproject.toml`（依存: `pillow`・`pillow-heif`）と `qwen_image_core/__init__.py`・`images.py`（正規化・サイズ）・`edit.py`（印・プロンプト）・`text.py`（`has_japanese`）・`seed.py`
2. `scripts/imagegen.py`・`imageedit.py` から純粋関数を移し、`scripts/` は `from qwen_image_core import …` に置き換える。`RefImage` のデータクラスも移す。**関数名・引数・戻り値は変えない**
3. `requirements.txt` に `-e ./packages/qwen_image_core` を足し、`.venv` に入れる（`scripts/setup.sh --reinstall` は vLLM の確認まで流すので、ここは `.venv/bin/pip install -e packages/qwen_image_core` でよい）
4. テスト: `packages/qwen_image_core/tests/` に、固定の画像（`bench/assets/` の小さいもの）で正規化・サイズ・印の合成・プロンプトを照合する。移す前の関数の出力を `tests/golden/` に残す
5. 確認: モックサーバーに向けて `scripts/cli.py` と `scripts/webui.py`（`--url http://127.0.0.1:8099`）が動く。実機は要らない

### Phase 2: DB と認証

1. `apps/api/app/db/`: `base.py`（UUIDv7・`created_at` / `updated_at`）、`models.py`（6 節の表）、`session.py`（async engine、1 リクエスト 1 トランザクション）、Alembic（`migrations/versions/0001_initial.py`）
2. `app/core/session.py`（Cookie の発行・照合・延長）、`password.py`（Argon2id、12 文字以上）、`github.py`（authorize URL・`state`・token 交換・`/user`・`/user/emails`・`/orgs/{org}/members/{user}`）、`mailer.py`（`none` / `smtp`）
3. `app/router/auth.py`・`me.py`・`admin.py`。`app/service/login.py` に「ログインできる人の判定」（許可一覧 → 招待 → Organization の順）をまとめる
4. 画面: `(auth)/login`・`signup`・`invite/[code]`・`password/forgot`・`password/reset/[token]`、`(app)/account`・`settings`（表示だけ）・`admin`（利用者・ログインできる人）。見た目は `mocks/pc/06`〜`13`・`mocks/mobile/07`
5. テスト: `respx` で GitHub をモック。許可一覧に無い・無効化・`state` 不一致・キャンセル・届かない、の 5 つの表示（#33 の 4.2 節）。失敗 10 回で 15 分止まる。本人確認のやり直しが要る口。セッションの期限と延長
6. e2e: Playwright でモックの OAuth サーバー（`tests/mock_github.py`。`/login/oauth/authorize` が即座に `code` 付きで戻る）を使う

### Phase 3: ジョブと生成

1. `app/worker/queue.py`（実行係。起動時に `running` → `failed(server_restart)`、`queued` を順に処理）、`events.py`（プロセス内 pub/sub と SSE）、`vllm_client.py`（httpx。`generations` / `edits` / `describe` / `translate` / `health` / `models`）
2. `app/router/jobs.py`・`server.py`。`POST /api/jobs/generate` は参考画像を `images`（uploaded）として保存してからジョブを作る
3. `app/files/store.py`（`data/` のパスの決まり、縮小版、SHA-256）
4. 目安の時間（直近 20 件の中央値）と行列の位置を `queue` に入れて返す
5. 画面: `(app)/page.tsx`（生成。`mocks/pc/01`・`mobile/01`・`02`）、`jobs`（`mocks/pc/04`・`mobile/03`）、ヘッダーの状態（5 秒ごと）と待ち行列。翻訳ボタン（`POST /api/jobs/translate` を待って欄を置き換え、「戻す」）。入力の保持（localStorage ＋ IndexedDB）
6. テスト: モックの vLLM（`tests/mock_vllm.py`。`image[]` の順番と JSON を記録し、1 件ずつ `asyncio.sleep` で待つ）で、2 枚の生成が 1 枚ずつ進む、待ちの取り消しが即時、実行中の取り消しが次の 1 枚から止まる、VRAM 不足（507）の理由が `vram` になる、再起動で `running` が `failed` になる
7. 実機: 利用者に確認してから `./setup.sh --background` の vLLM で 1 回生成し、`data/` と `images` に残ることを見る

### Phase 4: 編集・説明・ライブラリ

1. `POST /api/jobs/edit`: 元画像（`images`）と印（透過 PNG）を受け、`qwen_image_core.strokes_alpha` → 元画像に赤で合成 → `build_prompt(method, instruction)` → `edits` へ。結果の `parent_image_id` に元画像を入れる
2. `POST /api/jobs/describe`: 1〜4 枚。結果は `descriptions` に入れ、`images` に紐づける。`truncated` は `usage.completion_tokens >= max_tokens`
3. `GET /api/images`: `q` は `prompt ILIKE '%q%' OR prompt_ja ILIKE '%q%'`（`gin_trgm_ops`）、`kind`・期間・`size`・`favorite`。カーソルは `(created_at, id)`。縮小版だけを一覧で返す
4. 画面: `edit`（`mocks/pc/02`・`14`・`mobile/05`。キャンバスは `<canvas>` に描き、ストロークを透過 PNG で送る。1 本指で描く・2 本指で拡大移動・描く／見るの切り替え）、`describe`（`mocks/pc/03`・`mobile/06`）、`library`（`mocks/pc/05`・`mobile/04`。詳細・再利用・削除）、`settings`（`mocks/pc/13`。保存は `PUT /api/me/settings`）
5. テスト: 印の合成が `scripts/imageedit.py` の `prepare_edit` と同じ画素になる。「circled」を含まない指示に注意が出る。ライブラリの検索と権限（他人の画像は 404）

### Phase 5: コンテナと local

1. `docker/Dockerfile.api`（`python:3.12-slim` ＋ uv。`uv sync --frozen --no-dev`。`alembic.ini` も入れる）、`Dockerfile.web`（`node:24-slim`。`pnpm install --frozen-lockfile` → `next build` → `next start`。`output: 'standalone'`）、`Dockerfile.db`
2. `Dockerfile.vllm`: 先に `vllm/vllm-openai` の `v0.32.0` 系のタグと中の vLLM の版を確かめる。**合えば**それを `FROM` にし、`requirements.txt`（vllm-omni・GGUF プラグイン・plugin・qwen_image_core）を足す。**合わなければ** `nvidia/cuda:13.0.1-runtime-ubuntu24.04` ＋ Python 3.12 ＋ uv で `scripts/setup.sh --variant cu130` と同じ手順。`--build-arg VARIANT=cu129` も通す。起動は `scripts/serve.sh` を `HOST=0.0.0.0` で。healthcheck `/health`、`start_period: 600s`。`mem_limit` は full-layer に合わせて 36g
3. `compose.yaml` の全体: `db` → `vllm`（GPU・HF キャッシュを `:ro`・`HF_HUB_OFFLINE=1`・`logs/` は書かない）→ `api`（`VLLM_URL=http://vllm:8091`、`DATA_DIR=/data`、ボリューム `atelier-data`）→ `web`（`API_ORIGIN=http://api:8000`）。公開するのは `web` の 3000 だけ（`api` は中継経由）
4. `scripts/local.mjs`（web を build してから本番モードで起動。api は `--reload` なし）、`scripts/container.mjs`（前提の確認 → `docker compose --profile all up --build`）
5. 文書: README に 3 通りの起動・前提（Node・pnpm・Docker・NVIDIA Container Toolkit・`./setup.sh --no-serve` でモデルを先に取る）・データの場所とバックアップ。`doc/setup.md` と `doc/usage.md` に Web UI の節を足し、Gradio の節は「旧 UI」として残す
6. 確認: `start:local` と `start:container` のそれぞれで、ブラウザから 1 枚生成できる（#34 の完了条件。GPU を使うので利用者に確認してから）

### Phase 6: 仕上げ

- Playwright の 390×844 で生成・ジョブ・ライブラリ・アカウントの流れ。タップの大きさ（44 px）
- `@axe-core/playwright` で主要画面の違反 0
- `/api/me` の使用量（今日・今週）と、`/account` の表示
- エラー文言を `error.kind` ごとに 1 か所（`apps/web/src/lib/errors.ts`）にまとめる
- Gradio（`scripts/webui.py`・`outputs_browser.py`・`server_info.py` の一部）を外す issue を起票（この PR では消さない）

## 3. 確認に使うモック

| モック | 場所 | 内容 |
|---|---|---|
| vLLM | `apps/api/tests/mock_vllm.py` | `/health`・`/v1/models`・`/v1/images/generations`・`/edits`・`/describe`・`/v1/text/translate`。受けた JSON・`image[]` の順番を記録し、1×1 の PNG（シードで色を変える）を返す。`MOCK_VLLM_DELAY` で待ち時間、`MOCK_VLLM_FAIL=507` で VRAM 不足を再現 |
| GitHub | `apps/api/tests/mock_github.py` | `/login/oauth/authorize`（即座に `code` で戻る）・`/login/oauth/access_token`・`/user`・`/user/emails`・`/orgs/{org}/members/{user}`。`MOCK_GITHUB_USER` でユーザー名を変える |
| メール | `MAIL_PROVIDER=none` | 送らない。再設定のトークンはテストが DB から読む |

モックは `pytest` のフィクスチャとしても、`pnpm test:e2e` の前に起こすサーバーとしても使う。

## 4. この計画で決めていないこと（実装中に決めてよいもの）

- `apps/web` の状態管理（SWR か TanStack Query か）。小さいほうでよい
- 縮小版の形式（WEBP 固定でよいが、Pillow の版で `webp` が無ければ JPEG）
- SSE の中継が Next.js の dev サーバーで途切れるときの扱い（`NEXT_PUBLIC_API_ORIGIN` で直結し、CORS を足す）
- `images.prompt` の全文検索を `pg_trgm` 以外（`pg_bigm`）にするか。最初は `pg_trgm`
