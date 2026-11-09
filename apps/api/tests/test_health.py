import httpx

from app.config import Settings
from app.main import create_app


def _client(settings: Settings) -> httpx.AsyncClient:
    transport = httpx.ASGITransport(app=create_app(settings))
    return httpx.AsyncClient(transport=transport, base_url="http://test")


async def test_health_ok_without_database() -> None:
    async with _client(Settings(DATABASE_URL=None)) as client:
        res = await client.get("/api/health")
    assert res.status_code == 200
    assert res.json() == {"status": "ok"}


async def test_openapi_hidden_unless_debug() -> None:
    async with _client(Settings(DEBUG=False)) as client:
        assert (await client.get("/api/openapi.json")).status_code == 404
        assert (await client.get("/api/docs")).status_code == 404


async def test_openapi_shown_when_debug() -> None:
    async with _client(Settings(DEBUG=True)) as client:
        assert (await client.get("/api/openapi.json")).status_code == 200
        assert (await client.get("/api/docs")).status_code == 200
