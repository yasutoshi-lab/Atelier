"""エラーの形・CSRF（Origin の照合）・1 リクエスト 1 トランザクション・DB 無しの扱い。"""

import httpx
import pytest
from fastapi import APIRouter, FastAPI
from pydantic import BaseModel
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.config import Settings
from app.core.deps import DbSession
from app.core.errors import ApiError
from app.db.models import ServerSetting
from app.main import create_app
from tests.conftest import ORIGIN


class Body(BaseModel):
    name: str
    count: int


@pytest.fixture
def probe(app: FastAPI) -> FastAPI:
    router = APIRouter(prefix="/api/_probe")

    @router.post("/echo")
    async def echo(body: Body) -> Body:
        return body

    @router.post("/teapot")
    async def teapot() -> None:
        raise ApiError(418, "teapot", "I'm a teapot", extra={"retry_at": "later"})

    @router.post("/boom")
    async def boom() -> None:
        raise RuntimeError("boom")

    @router.post("/settings/{key}")
    async def put_setting(key: str, db: DbSession, fail: bool = False) -> dict[str, str]:
        db.add(ServerSetting(key=key, value=1))
        await db.flush()
        if fail:
            raise ApiError(409, "conflict", "あとで失敗する")
        return {"key": key}

    @router.post("/commit-then-fail/{key}")
    async def commit_then_fail(key: str, db: DbSession) -> None:
        db.add(ServerSetting(key=key, value=1))
        await db.commit()
        raise ApiError(401, "unauthenticated", "記録は残す")

    app.include_router(router)
    return app


# ---------------------------------------------------------------- エラーの形


async def test_unknown_route_is_not_found(client: httpx.AsyncClient) -> None:
    res = await client.get("/api/nothing")
    assert res.status_code == 404
    assert res.json() == {"error": {"kind": "not_found", "message": "Not Found"}}


async def test_method_not_allowed(client: httpx.AsyncClient) -> None:
    res = await client.post("/api/health")
    assert res.status_code == 405
    assert res.json()["error"]["kind"] == "method_not_allowed"


async def test_validation_error_shape(probe, client: httpx.AsyncClient) -> None:
    res = await client.post("/api/_probe/echo", json={"name": "x", "count": "many"})
    assert res.status_code == 422
    error = res.json()["error"]
    assert error["kind"] == "invalid"
    assert "count" in error["message"]
    assert error["fields"] == [{"loc": ["count"], "message": error["fields"][0]["message"]}]


async def test_api_error_shape(probe, client: httpx.AsyncClient) -> None:
    res = await client.post("/api/_probe/teapot")
    assert res.status_code == 418
    assert res.json() == {
        "error": {"kind": "teapot", "message": "I'm a teapot", "retry_at": "later"}
    }


async def test_unhandled_error_is_internal(probe, app: FastAPI) -> None:
    transport = httpx.ASGITransport(app=app, raise_app_exceptions=False)
    async with httpx.AsyncClient(
        transport=transport, base_url="http://test", headers={"Origin": ORIGIN}
    ) as c:
        res = await c.post("/api/_probe/boom")
    assert res.status_code == 500
    assert res.json()["error"]["kind"] == "internal"
    assert "boom" not in res.text


# ---------------------------------------------------------------- CSRF


async def test_post_without_origin_or_referer_is_rejected(probe, client) -> None:
    client.headers.pop("Origin")
    res = await client.post("/api/_probe/echo", json={"name": "x", "count": 1})
    assert res.status_code == 403
    assert res.json()["error"]["kind"] == "origin_not_allowed"


@pytest.mark.parametrize("method", ["POST", "PUT", "PATCH", "DELETE"])
async def test_foreign_origin_is_rejected(probe, client, method) -> None:
    res = await client.request(
        method, "/api/_probe/echo", headers={"Origin": "http://evil.example"}
    )
    assert res.status_code == 403
    assert res.json()["error"]["kind"] == "origin_not_allowed"


async def test_null_origin_is_rejected(probe, client) -> None:
    res = await client.post("/api/_probe/echo", headers={"Origin": "null"})
    assert res.status_code == 403


async def test_referer_is_used_without_origin(probe, client) -> None:
    client.headers.pop("Origin")
    ok = await client.post(
        "/api/_probe/echo",
        json={"name": "x", "count": 1},
        headers={"Referer": f"{ORIGIN}/jobs?x=1"},
    )
    assert ok.status_code == 200
    ng = await client.post(
        "/api/_probe/echo",
        json={"name": "x", "count": 1},
        headers={"Referer": "http://evil.example/"},
    )
    assert ng.status_code == 403


async def test_allowed_origin_passes(probe, client) -> None:
    res = await client.post("/api/_probe/echo", json={"name": "x", "count": 1})
    assert res.status_code == 200
    assert res.json() == {"name": "x", "count": 1}


async def test_get_is_not_checked(client) -> None:
    client.headers.pop("Origin")
    assert (await client.get("/api/health")).status_code == 200


# ---------------------------------------------------------------- トランザクション


async def _count(db: AsyncSession) -> int:
    return (await db.execute(select(func.count()).select_from(ServerSetting))).scalar_one()


async def test_commit_on_success(probe, client, db) -> None:
    assert (await client.post("/api/_probe/settings/a")).status_code == 200
    assert await _count(db) == 1


async def test_rollback_on_error(probe, client, db) -> None:
    res = await client.post("/api/_probe/settings/a", params={"fail": "true"})
    assert res.status_code == 409
    assert await _count(db) == 0


async def test_commit_before_raise_keeps_rows(probe, client, db) -> None:
    assert (await client.post("/api/_probe/commit-then-fail/a")).status_code == 401
    assert await _count(db) == 1


async def test_db_routes_are_503_without_database_url() -> None:
    app = create_app(Settings(DATABASE_URL=None, ALLOWED_ORIGINS=[ORIGIN]))
    async with httpx.AsyncClient(
        transport=httpx.ASGITransport(app=app), base_url="http://test"
    ) as c:
        assert (await c.get("/api/health")).status_code == 200
        c.cookies.set("atelier_session", "x")
        res = await c.get("/api/me")
    assert res.status_code == 503
    assert res.json()["error"]["kind"] == "db_unavailable"


def test_short_session_secret_is_rejected() -> None:
    with pytest.raises(ValueError, match="SESSION_SECRET"):
        Settings(SESSION_SECRET="short")
