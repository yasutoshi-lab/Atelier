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
