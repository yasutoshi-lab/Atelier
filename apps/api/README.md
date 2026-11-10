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

uv run pytest                                  # テスト
uv run ruff check . && uv run ruff format --check .   # lint
```

環境変数は設計の 5.6 節（`app/config.py`）。相対パスの既定（`DATA_DIR=../../data` など）は `apps/api` から解決する。
