"""FastAPI の組み立て。

起動: apps/api で `uv run uvicorn app.main:app --port 8000`

- DB の engine は lifespan で作り `app.state.db`（app.db.session.Database）に置く。
  DATABASE_URL が無くても起動はする（/api/health は DB を見ない。DB を使う口は 503）
- ルートは `app/router/*.py` の `router` を自動で登録する（app/router/__init__.py）。
  ここには足さない
- 実行係（app.worker.queue.JobWorker）は lifespan で起こし、`app.state.worker` に置く。
  `create_app(start_worker=False)` なら起こさない。SSE の pub/sub（`app.state.events`）は
  lifespan によらず create_app で作る（テストは lifespan を通らない）
"""

import logging
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

from fastapi import FastAPI

from app.config import Settings, get_settings
from app.core.csrf import OriginCheckMiddleware
from app.core.errors import install_error_handlers
from app.db.session import create_database
from app.router import include_routers
from app.worker import queue as job_queue
from app.worker.events import EventBus

log = logging.getLogger(__name__)


@asynccontextmanager
async def lifespan(app: FastAPI) -> AsyncIterator[None]:
    settings: Settings = app.state.settings
    # テストは lifespan を通さずに app.state.db を差し替える。ここは本番・開発の経路
    owned = None
    if getattr(app.state, "db", None) is None:
        if settings.DATABASE_URL:
            owned = app.state.db = create_database(settings.DATABASE_URL)
        else:
            log.warning("DATABASE_URL が設定されていません。DB を使う口は 503 を返します")
    try:
        if app.state.start_worker:
            await job_queue.start_worker(app)
        yield
    finally:
        await job_queue.stop_worker(app)
        app.state.events.close_all()
        if owned is not None:
            await owned.dispose()
            app.state.db = None


def create_app(settings: Settings | None = None, *, start_worker: bool = True) -> FastAPI:
    settings = settings or get_settings()
    # OpenAPI と docs は DEBUG=1 のときだけ出す
    docs = settings.DEBUG
    app = FastAPI(
        title="Atelier with Qwen API",
        version="0.1.0",
        openapi_url="/api/openapi.json" if docs else None,
        docs_url="/api/docs" if docs else None,
        redoc_url=None,
        lifespan=lifespan,
    )
    app.state.settings = settings
    app.state.db = None
    app.state.events = EventBus()
    app.state.worker = None
    app.state.start_worker = start_worker

    install_error_handlers(app)
    app.add_middleware(OriginCheckMiddleware, allowed_origins=settings.ALLOWED_ORIGINS)

    @app.get("/api/health", tags=["health"])
    async def health() -> dict[str, str]:
        """Backend 自身の生存（compose の healthcheck）。DB や vLLM は見ない。"""
        return {"status": "ok"}

    include_routers(app)
    return app


app = create_app()
