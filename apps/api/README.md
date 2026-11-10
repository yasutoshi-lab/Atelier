# apps/api

Atelier with Qwen の Backend（FastAPI）。設計は [doc/design/app-architecture.md](../../doc/design/app-architecture.md) の 5 節。
独立した uv プロジェクトで、仮想環境は `apps/api/.venv`（ルートの `.venv` は vLLM 用なので使わない）。

以下はすべて `apps/api` で打つ。

```bash
uv sync                                        # 依存を入れる
uv run uvicorn app.main:app --reload --port 8000
curl -s localhost:8000/api/health              # {"status":"ok"}
DEBUG=1 uv run uvicorn app.main:app --port 8000 # /api/docs・/api/openapi.json を出す

# DB を用意してマイグレーション（DATABASE_URL が要る。DB の名前は起動方法ごと。start:dev は atelier_dev）
export DATABASE_URL=postgresql+psycopg://atelier:<password>@127.0.0.1:5432/atelier_dev
uv run python -m app.db.ensure                 # DB が無ければ作る
uv run alembic upgrade head

# テスト（compose の db が要る。ワーカーごとに atelier_test_<worker> を作り直す）
DB_PORT=5432 uv run pytest -n 4                # 接続先は TEST_DATABASE_URL で変えられる
uv run ruff check . && uv run ruff format --check .   # lint
```

POST / PUT / PATCH / DELETE は `Origin`（無ければ `Referer`）が `ALLOWED_ORIGINS` に無いと 403 になる。
curl では `-H 'Origin: http://localhost:3000'` を付ける。

構成: ルートは `app/router/<名前>.py` に `router` を置けば自動で登録される。依存は `app/core/deps.py`
（`DbSession`・`CurrentUser`・`AdminUser` ほか）、エラーは `app/core/errors.py` の `ApiError`、
テストのフィクスチャは `tests/conftest.py` の docstring。

環境変数は設計の 5.6 節（`app/config.py`）。相対パスの既定（`DATA_DIR=../../data` など）は `apps/api` から解決する。

## 認証（Phase 2）

口の一覧と callback の戻し方は `app/router/auth.py`・`me.py`・`admin.py` の docstring。
ログインできる人の判定は `app/service/login.py`。

### モックの GitHub（e2e・手元の確認）

`tests/mock_github.py`。`/login/oauth/authorize` は画面を出さずに `code` 付きで戻す。

```bash
uv run python -m tests.mock_github --port 8211          # MOCK_GITHUB_USER=octocat（既定）でログインしたことにする
MOCK_GITHUB_USER=alice MOCK_GITHUB_DENY=1 uv run python -m tests.mock_github --port 8211   # キャンセルを再現
curl -s -X POST localhost:8211/_mock/config -H 'content-type: application/json' -d '{"user":"bob"}'  # 起動後に変える
```

環境変数: `MOCK_GITHUB_USER`・`MOCK_GITHUB_DENY=1`・`MOCK_GITHUB_ORG_MEMBERS=a,b`。
ブラウザごとに変えるならモックのオリジンに Cookie `mock_github_user` / `mock_github_deny=1`。
`POST /_mock/config` の `fail`（`{"/user": 502}`）で GitHub の障害を再現できる。

Backend をモックに向けて起こす（e2e。値はダミーでよい）:

```bash
DATABASE_URL=postgresql+psycopg://atelier:atelier@127.0.0.1:5432/atelier \
SESSION_SECRET=dev-session-secret-0123456789abcdef \
GITHUB_CLIENT_ID=mock-client GITHUB_CLIENT_SECRET=mock-secret \
GITHUB_OAUTH_URL=http://127.0.0.1:8211 GITHUB_API_URL=http://127.0.0.1:8211 \
ALLOWED_ORIGINS=http://localhost:3000 ADMIN_GITHUB_LOGIN=octocat \
uv run uvicorn app.main:app --port 8000
```

`GITHUB_REDIRECT_URL` の既定は `${ALLOWED_ORIGINS の先頭}/api/auth/github/callback`（画面の
Next.js が Backend へ中継する）。画面を通さず curl で試すときは
`GITHUB_REDIRECT_URL=http://127.0.0.1:8000/api/auth/github/callback` にする。
`MAIL_PROVIDER=none`（既定）のときは、再設定のメールはプロセスのメモリ（`app.state.mailer.outbox`）
に残るだけ。e2e でパスワードを試すときは管理者の一時パスワード
（`POST /api/admin/users/{id}/password-reset`）を使う。

## ジョブと生成（Phase 3）

- 実行係（`app/worker/queue.py`）は lifespan で 1 つ起きる（`create_app(start_worker=False)` で止められる）。
  vLLM への HTTP は `app/worker/vllm_client.py`、SSE の pub/sub は `app/worker/events.py`、
  `data/` のパスと縮小版は `app/files/store.py`
- 口: `POST /api/jobs/generate`（multipart）・`POST /api/jobs/translate`・`GET /api/jobs`・
  `GET /api/jobs/{id}`・`DELETE /api/jobs/{id}`（リクエストと、作った画像・説明文を消す。#70）・`POST /api/jobs/{id}/cancel`・`POST /api/jobs/{id}/retry`・
  `GET /api/jobs/queue`・`GET /api/jobs/events`（SSE）・`POST /api/images/upload`・
  `GET /api/images/{id}`・`/file`・`/thumb`・`GET /api/server/status`
- テストの vLLM は**常にモック**（`tests/jobs/conftest.py` が VLLM_URL をモックに向ける）。
  8091 の実機の vLLM にはつながない

### e2e 用のモック vLLM と、ログイン済みのセッション

```bash
# モック vLLM（GPU なし。小さい PNG を返す）。振る舞いは tests/mock_vllm.py の docstring
uv run python -m tests.mock_vllm --port 8199                  # MOCK_VLLM_DELAY=2・MOCK_VLLM_FAIL=507 も効く
curl -s -X POST localhost:8199/_mock/config -d '{"delay": 1}' # 動いている最中に変える
curl -s localhost:8199/_mock/requests                         # 受けた要求（image[] の順番など）

# 利用者とセッションを DB に作り、Cookie atelier_session の値を 1 行で出す（テスト専用）
export DATABASE_URL=postgresql+psycopg://atelier:atelier@127.0.0.1:5432/atelier
uv run alembic upgrade head
uv run python -m tests.seed_session --login e2e-user          # --role admin・--remember

# Backend をモックに向けて起こす（DATA_DIR は一時ディレクトリに）
SESSION_SECRET=e2e-secret-0123456789abcdef0123456789 VLLM_URL=http://127.0.0.1:8199 \
  VLLM_INFO_FILE=/tmp/atelier-e2e/none.json DATA_DIR=/tmp/atelier-e2e/data \
  uv run uvicorn app.main:app --port 8000
```

## 編集・説明・ライブラリ（Phase 4）

- 口: `POST /api/jobs/edit`（multipart。印は `mark` に透過 PNG）・`POST /api/jobs/describe`
  （multipart。`image_ids[]` か `images[]` で 1〜4 枚）・`GET /api/images`（検索・絞り込み・
  カーソル）・`GET /api/images/{id}`（参考画像・印・説明文つき）・`PATCH /api/images/{id}`
  （`{"favorite": true}`）・`DELETE /api/images/{id}`（行は論理削除。実体・縮小版のファイルと説明文は消す。#70）・`GET /api/images/{id}/lineage`・
  `PATCH /api/jobs/{id}/text`（完了した説明文を直す。`{"text": "…"}`）・`GET /api/images/requests`
  （同じジョブの画像を 1 件にまとめた一覧。絞り込みは `GET /api/images` と同じ）・`GET /api/images?job_id=`
  （1 つのリクエストの画像）。入力と出力は各ルートの docstring
- 説明文は vLLM へ `stream=true` で送り、途中の全文を SSE の `partial` イベント（`{"job_id", "text"}`）で
  持ち主に流す。DB には残さない
- 印の合成は `app/service/edit.py`（`scripts/imageedit.py` の `prepare_edit` と同じ手順。
  `tests/jobs/test_edit.py` が prepare_edit を import して画素とプロンプトを比べる）
- ライブラリの一覧は生成と編集だけ（`kind=uploaded` でアップロードも）。印は出さない
- モック vLLM の説明文は `POST /_mock/config` の `describe_text`・`describe_tokens`・`stream_step`
  （stream のときに途中の文を送る間隔）
  （completion_tokens。max_tokens と小さいほう）で変えられる。`image[]` の中身は
  `state.blobs[sha256]`、大きさは記録の `width`・`height`

## 使用量（Phase 6）

`GET /api/me` の `usage.today`・`usage.week` と管理者の一覧の `usage_today` は `app/service/usage.py`。
生成・編集の画像の枚数（削除済みも数える）を、日本時間の 0:00（今日）・月曜 0:00（今週）から数える。
上限（`daily_limit`・`weekly_limit`）による受付の制限は M2。
