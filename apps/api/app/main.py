"""FastAPI の組み立て。

起動: apps/api で `uv run uvicorn app.main:app --port 8000`
Phase 0 では DB にも vLLM にも触らない（実行係の起動は Phase 3 で lifespan に足す）。
"""

from fastapi import FastAPI

from app.config import Settings, get_settings


def create_app(settings: Settings | None = None) -> FastAPI:
    settings = settings or get_settings()
    # OpenAPI と docs は DEBUG=1 のときだけ出す
    docs = settings.DEBUG
    app = FastAPI(
        title="Atelier with Qwen API",
        version="0.1.0",
        openapi_url="/api/openapi.json" if docs else None,
        docs_url="/api/docs" if docs else None,
        redoc_url=None,
    )

    @app.get("/api/health", tags=["health"])
    async def health() -> dict[str, str]:
        """Backend 自身の生存（compose の healthcheck）。DB や vLLM は見ない。"""
        return {"status": "ok"}

    return app


app = create_app()
