"""app.cli.create_user（メールアドレスとパスワードの利用者を作る。#99）。"""

import argparse
import io

import httpx
import pytest
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.cli.create_user import CreateUserError, create_user, main, run
from app.config import Settings
from app.core.security import utcnow
from app.db.enums import UserRole
from app.db.models import User, UserSession
from tests.conftest import LoginAs, MakeUser

PASSWORD = "correct horse battery"


def args(**over: object) -> argparse.Namespace:
    base = {
        "email": "Admin@Example.com",
        "name": None,
        "role": "admin",
        "must_change": False,
        "update": False,
    }
    return argparse.Namespace(**{**base, **over})


async def test_created_user_can_log_in(
    settings: Settings, db: AsyncSession, client: httpx.AsyncClient
) -> None:
    summary = await run(args(), PASSWORD, settings)
    assert summary == "利用者を作りました: admin@example.com（admin）"

    user = await db.scalar(select(User).where(User.email == "admin@example.com"))
    assert user is not None
    assert user.github_id is None
    assert user.display_name == "admin"
    assert user.must_change_password is False

    res = await client.post(
        "/api/auth/login", json={"email": "admin@example.com", "password": PASSWORD}
    )
    assert res.status_code == 200, res.text
    body = res.json()
    assert body["user"]["role"] == "admin"
    assert body["user"]["github"] is None


async def test_must_change(db: AsyncSession) -> None:
    result = await create_user(
        db,
        email="u@example.com",
        name="利用者",
        password=PASSWORD,
        role=UserRole.USER,
        must_change=True,
    )
    assert result.created
    assert result.user.display_name == "利用者"
    assert result.user.must_change_password is True


async def test_duplicate_needs_update(db: AsyncSession, make_user: MakeUser) -> None:
    await make_user(password="old password 1234", email="u@example.com")
    with pytest.raises(CreateUserError, match="--update"):
        await create_user(
            db, email="U@example.com", name=None, password=PASSWORD, role=UserRole.USER
        )


async def test_update_overwrites_and_revokes(
    db: AsyncSession, make_user: MakeUser, login_as: LoginAs, client: httpx.AsyncClient
) -> None:
    user = await make_user(password="old password 1234", email="u@example.com")
    session = await login_as(user)
    user.disabled_at = utcnow()
    await db.commit()

    result = await create_user(
        db,
        email="u@example.com",
        name=None,
        password=PASSWORD,
        role=UserRole.ADMIN,
        update=True,
    )
    await db.commit()
    assert not result.created
    assert result.user.role == UserRole.ADMIN
    assert result.user.disabled_at is None
    revoked = await db.scalar(select(UserSession.revoked_at).where(UserSession.id == session.id))
    assert revoked is not None

    client.cookies.clear()
    res = await client.post(
        "/api/auth/login", json={"email": "u@example.com", "password": PASSWORD}
    )
    assert res.status_code == 200, res.text


async def test_update_keeps_role_when_omitted(db: AsyncSession, make_user: MakeUser) -> None:
    await make_user(password="old password 1234", email="a@example.com", role=UserRole.ADMIN)
    result = await create_user(db, email="a@example.com", name=None, password=PASSWORD, update=True)
    assert result.user.role == UserRole.ADMIN
    assert result.summary() == "利用者のパスワードを上書きしました: a@example.com（admin）"


@pytest.mark.parametrize(
    ("email", "password", "message"),
    [
        ("no-at-mark", PASSWORD, "メールアドレス"),
        ("u@example.com", "short", "12 文字以上"),
    ],
)
async def test_invalid_input(db: AsyncSession, email: str, password: str, message: str) -> None:
    with pytest.raises(CreateUserError, match=message):
        await create_user(db, email=email, name=None, password=password, role=UserRole.USER)


def test_main_without_database_url(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv("DATABASE_URL", raising=False)
    assert main(["--email", "u@example.com"]) == 2


def test_main_rejects_short_password_from_stdin(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    monkeypatch.setenv("DATABASE_URL", "postgresql+psycopg://x:y@127.0.0.1:1/none")
    monkeypatch.setattr("sys.stdin", io.StringIO("short\n"))
    assert main(["--email", "u@example.com", "--password-stdin"]) == 1
    assert "12 文字以上" in capsys.readouterr().err
