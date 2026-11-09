"""セッションの照合・延長（get_current_user）と require_admin。"""

from datetime import UTC, datetime, timedelta

import httpx
import pytest
from fastapi import APIRouter, FastAPI
from sqlalchemy import update
from sqlalchemy.ext.asyncio import AsyncSession

from app.config import Settings
from app.core.deps import AdminUser, CurrentUser, DbSession
from app.core.security import SESSION_COOKIE, hash_token
from app.db.enums import UserRole
from app.db.models import User, UserSession


async def _set(db: AsyncSession, session: UserSession, **values: object) -> None:
    await db.execute(update(UserSession).where(UserSession.id == session.id).values(**values))
    await db.commit()


def _unauthenticated(res: httpx.Response) -> bool:
    return res.status_code == 401 and res.json() == {
        "error": {"kind": "unauthenticated", "message": "ログインしてください"}
    }


async def test_no_cookie_is_401(client: httpx.AsyncClient) -> None:
    assert _unauthenticated(await client.get("/api/me"))


async def test_unknown_token_is_401(client: httpx.AsyncClient) -> None:
    client.cookies.set(SESSION_COOKIE, "not-a-session")
    assert _unauthenticated(await client.get("/api/me"))


async def test_me_returns_user_and_session(client, make_user, login_as) -> None:
    user = await make_user(display_name="Alice")
    session = await login_as(user)
    res = await client.get("/api/me")
    assert res.status_code == 200
    body = res.json()
    assert body["user"]["id"] == str(user.id)
    assert body["user"]["display_name"] == "Alice"
    assert body["user"]["role"] == body["role"] == "user"
    assert datetime.fromisoformat(body["session"]["expires_at"]) == session.expires_at


async def test_token_is_stored_hashed(client, db, make_user, login_as) -> None:
    session = await login_as(await make_user())
    token = client.cookies[SESSION_COOKIE]
    assert session.token_hash == hash_token(token) != token
    assert len(token) >= 43  # 32 バイト


@pytest.mark.parametrize("field", ["expired", "revoked", "disabled"])
async def test_invalid_session_is_401(client, db, make_user, login_as, field) -> None:
    user = await make_user()
    session = await login_as(user)
    now = datetime.now(UTC)
    if field == "expired":
        await _set(db, session, expires_at=now - timedelta(seconds=1))
    elif field == "revoked":
        await _set(db, session, revoked_at=now)
    else:
        await db.execute(update(User).where(User.id == user.id).values(disabled_at=now))
        await db.commit()
    assert _unauthenticated(await client.get("/api/me"))


@pytest.mark.parametrize("remember", [False, True])
async def test_extends_after_interval(client, db, make_user, login_as, settings, remember) -> None:
    session = await login_as(await make_user(), remember=remember)
    old = datetime.now(UTC) - timedelta(minutes=5)
    await _set(db, session, last_used_at=old, expires_at=old + timedelta(hours=1))

    started = datetime.now(UTC)
    assert (await client.get("/api/me")).status_code == 200
    await db.refresh(session)
    assert session.last_used_at >= started - timedelta(seconds=1)
    lifetime = (
        timedelta(days=settings.SESSION_REMEMBER_DAYS)
        if remember
        else timedelta(hours=settings.SESSION_IDLE_HOURS)
    )
    assert abs(session.expires_at - (session.last_used_at + lifetime)) < timedelta(seconds=1)


async def test_no_write_within_interval(client, db, make_user, login_as) -> None:
    session = await login_as(await make_user())
    recent = datetime.now(UTC) - timedelta(seconds=10)
    await _set(db, session, last_used_at=recent)
    assert (await client.get("/api/me")).status_code == 200
    await db.refresh(session)
    assert session.last_used_at == recent


@pytest.fixture
def probe(app: FastAPI) -> FastAPI:
    """依存の確かめ用のルートを足す。"""
    router = APIRouter(prefix="/api/_probe")

    @router.get("/admin")
    async def admin_only(user: AdminUser) -> dict[str, str]:
        return {"role": user.role}

    @router.get("/same-session")
    async def same_session(user: CurrentUser, db: DbSession) -> dict[str, bool]:
        # get_current_user が読んだ行と、ルートの DbSession が同じ AsyncSession にある
        return {"same": user in db}

    app.include_router(router)
    return app


async def test_require_admin(probe, client, make_user, login_as) -> None:
    assert _unauthenticated(await client.get("/api/_probe/admin"))

    await login_as(await make_user())
    res = await client.get("/api/_probe/admin")
    assert res.status_code == 403
    assert res.json()["error"]["kind"] == "forbidden"

    await login_as(await make_user(role=UserRole.ADMIN))
    res = await client.get("/api/_probe/admin")
    assert res.status_code == 200
    assert res.json() == {"role": "admin"}


async def test_db_session_is_shared_with_current_user(probe, client, make_user, login_as) -> None:
    await login_as(await make_user())
    assert (await client.get("/api/_probe/same-session")).json() == {"same": True}


async def test_separate_clients_are_separate_users(make_client, make_user, login_as) -> None:
    a, b = make_client(), make_client()
    await login_as(await make_user(display_name="A"), client=a)
    await login_as(await make_user(display_name="B"), client=b)
    assert (await a.get("/api/me")).json()["user"]["display_name"] == "A"
    assert (await b.get("/api/me")).json()["user"]["display_name"] == "B"


async def test_cookie_attributes(settings: Settings) -> None:
    from fastapi import Response

    from app.core.security import set_session_cookie

    for remember, secure in [(False, False), (True, True)]:
        response = Response()
        session = UserSession(remember=remember)
        set_session_cookie(
            response, "tok", session, settings.model_copy(update={"COOKIE_SECURE": secure})
        )
        header = response.headers["set-cookie"]
        assert header.startswith(f"{SESSION_COOKIE}=tok;")
        assert "HttpOnly" in header and "SameSite=lax" in header and "Path=/" in header
        assert ("Max-Age=" in header) is remember
        assert ("Secure" in header) is secure
