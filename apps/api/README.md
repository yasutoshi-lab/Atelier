# apps/api

Atelier with Qwen の Backend（FastAPI）。設計は [doc/design/app-architecture.md](../../doc/design/app-architecture.md) の 5 節。
独立した uv プロジェクトで、仮想環境は `apps/api/.venv`（ルートの `.venv` は vLLM 用なので使わない）。

以下はすべて `apps/api` で打つ。

```bash
uv sync                                        # 依存を入れる
uv run uvicorn app.main:app --reload --port 8000
curl -s localhost:8000/api/health              # {"status":"ok"}
DEBUG=1 uv run uvicorn app.main:app --port 8000 # /api/docs・/api/openapi.json を出す

# DB のマイグレーション（DATABASE_URL が要る）
DATABASE_URL=postgresql+psycopg://atelier:<password>@127.0.0.1:5432/atelier uv run alembic upgrade head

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
