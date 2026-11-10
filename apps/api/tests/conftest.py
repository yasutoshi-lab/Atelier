"""テストの土台（DB・アプリ・利用者・ログイン）。

## 前提

compose の db を起こしておく（apps/api の外で）:

    DB_PORT=55433 docker compose --profile db up -d --wait db   # ポートは worktree ごとに変える
    cd apps/api && DB_PORT=55433 uv run pytest -n 4

接続先は `TEST_DATABASE_URL`（既定
`postgresql+psycopg://atelier:atelier@127.0.0.1:${DB_PORT:-5432}/atelier_test`）。
pytest-xdist のワーカーごとに `<DB 名>_<worker>`（`atelier_test_gw0` など。-n なしは
`atelier_test_master`）を作り直し、Alembic の head まで流す。テストごとに全表を TRUNCATE する。

## フィクスチャ

- `client`: httpx.AsyncClient（ASGITransport）。`Origin: http://localhost:3000` を既定で付ける
  （CSRF の照合を通すため。外したいときは `headers={"Origin": ""}` ではなく
  `client.headers.pop("Origin")`）。lifespan は通らないので、実行係などを起こす Phase 3 は
  `app` フィクスチャを使って自分で起こす
- `make_client()`: 同じアプリに向けた別の client（別の利用者として同時に操作するとき）
- `app`: FastAPI。`app.state.db` はテスト用の Database。ルートを足して試すときは
  `app.include_router(...)` してから client を使う
- `settings`: テスト用の Settings（`ALLOWED_ORIGINS=[ORIGIN]`・`SESSION_SECRET` あり）。
  変えたいテストは `settings` を上書きするフィクスチャを置く（`app` がそれで作られる）
- `db`: AsyncSession。**アプリから見えるようにするには `await db.commit()`**（アプリは別の
  接続を使う）。アプリが書いたものを読むときは `await db.refresh(obj)` か select し直す
- `database`: テスト用の `app.db.session.Database`（NullPool）。実行係に渡すときなど
- `make_user(role=..., github_login=..., password=..., email=..., disabled=...)`: 利用者を作って
  commit する。`password` を渡せばパスワードの利用者（Argon2id。テスト用に軽い設定）、
  `github_login` を渡すか何も渡さなければ GitHub の利用者（github_id は自動）
- `login_as(user, remember=False, client=None)`: `create_session` でセッションを作って commit し、
  client に Cookie を付ける。作った UserSession を返す（生のトークンは
  `client.cookies[SESSION_COOKIE]`）

## 例

    async def test_admin_only(client, make_user, login_as):
        user = await make_user(role=UserRole.ADMIN)
        await login_as(user)
        res = await client.post("/api/admin/allowlist", json={"github_login": "octocat"})
        assert res.status_code == 201

エラーは `res.json()["error"]["kind"]` で確かめる。
"""

import itertools
import os
from collections.abc import AsyncIterator, Awaitable, Callable
from datetime import UTC, datetime

import httpx
import psycopg
import pytest
from alembic import command
from alembic.config import Config
from argon2 import PasswordHasher
from fastapi import FastAPI
from sqlalchemy import text
from sqlalchemy.engine import make_url
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.pool import NullPool

from app.config import API_DIR, Settings
from app.core.security import SESSION_COOKIE, create_session
from app.db.base import Base
from app.db.enums import UserRole
from app.db.models import User, UserSession
from app.db.session import Database, create_database
from app.main import create_app

ORIGIN = "http://localhost:3000"
TEST_SECRET = "test-session-secret-0123456789abcdef"
# テストのパスワードは軽い設定でハッシュする
# （検証側の PasswordHasher() はハッシュに書かれた設定で照合するので、そのまま通る）
TEST_HASHER = PasswordHasher(time_cost=1, memory_cost=8, parallelism=1)


def _base_test_url() -> str:
    default = (
        f"postgresql+psycopg://atelier:atelier@127.0.0.1:{os.environ.get('DB_PORT', '5432')}"
        "/atelier_test"
    )
    return os.environ.get("TEST_DATABASE_URL", default)


def _admin_conninfo(url: str) -> str:
    """CREATE / DROP DATABASE を流す接続（保守用の postgres DB）。"""
    return (
        make_url(url)
        .set(drivername="postgresql", database="postgres")
        .render_as_string(hide_password=False)
    )


def recreate_database(url: str) -> None:
    name = make_url(url).database
    with psycopg.connect(_admin_conninfo(url), autocommit=True) as conn:
        conn.execute(f'DROP DATABASE IF EXISTS "{name}" WITH (FORCE)')
        conn.execute(f'CREATE DATABASE "{name}"')


def drop_database(url: str) -> None:
    name = make_url(url).database
    with psycopg.connect(_admin_conninfo(url), autocommit=True) as conn:
        conn.execute(f'DROP DATABASE IF EXISTS "{name}" WITH (FORCE)')


def alembic_config(url: str) -> Config:
    """alembic.ini を読まない Config（ini の logging 設定で pytest のロガーを止めないため）。"""
    cfg = Config()
    cfg.set_main_option("script_location", str(API_DIR / "app" / "db" / "migrations"))
    cfg.attributes["database_url"] = url
    return cfg


@pytest.fixture(scope="session")
def database_url(worker_id: str) -> str:
    """ワーカー専用の DB を作り直し、Alembic の head まで流した URL。"""
    base = make_url(_base_test_url())
    url = base.set(database=f"{base.database}_{worker_id}").render_as_string(hide_password=False)
    try:
        recreate_database(url)
    except psycopg.OperationalError as e:
        pytest.exit(
            f"テスト用の DB につながりません（{base.render_as_string()}）。"
            f"compose の db を起こし、DB_PORT か TEST_DATABASE_URL を合わせてください: {e}",
            returncode=2,
        )
    command.upgrade(alembic_config(url), "head")
    yield url
    drop_database(url)


@pytest.fixture
def settings(database_url: str) -> Settings:
    return Settings(
        DATABASE_URL=database_url,
        SESSION_SECRET=TEST_SECRET,
        ALLOWED_ORIGINS=[ORIGIN],
        COOKIE_SECURE=False,
        DEBUG=False,
    )


@pytest.fixture
async def database(settings: Settings) -> AsyncIterator[Database]:
    assert settings.DATABASE_URL
    database = create_database(settings.DATABASE_URL, poolclass=NullPool)
    tables = ", ".join(f'"{t.name}"' for t in Base.metadata.sorted_tables)
    async with database.engine.begin() as conn:
        await conn.execute(text(f"TRUNCATE {tables} RESTART IDENTITY CASCADE"))
    yield database
    await database.dispose()


@pytest.fixture
def app(settings: Settings, database: Database) -> FastAPI:
    app = create_app(settings)
    app.state.db = database
    return app


@pytest.fixture
async def make_client(app: FastAPI) -> AsyncIterator[Callable[[], httpx.AsyncClient]]:
    clients: list[httpx.AsyncClient] = []

    def _make() -> httpx.AsyncClient:
        c = httpx.AsyncClient(
            transport=httpx.ASGITransport(app=app),
            base_url="http://test",
            headers={"Origin": ORIGIN},
        )
        clients.append(c)
        return c

    yield _make
    for c in clients:
        await c.aclose()


@pytest.fixture
def client(make_client: Callable[[], httpx.AsyncClient]) -> httpx.AsyncClient:
    return make_client()


@pytest.fixture
async def db(database: Database) -> AsyncIterator[AsyncSession]:
    async with database.session() as session:
        yield session


_seq = itertools.count(1)

MakeUser = Callable[..., Awaitable[User]]


@pytest.fixture
def make_user(db: AsyncSession) -> MakeUser:
    async def _make(
        *,
        role: UserRole = UserRole.USER,
        github_login: str | None = None,
        password: str | None = None,
        email: str | None = None,
        display_name: str | None = None,
        disabled: bool = False,
        **fields: object,
    ) -> User:
        n = next(_seq)
        if github_login is None and password is None:
            github_login = f"user{n}"
        user = User(
            display_name=display_name or github_login or f"User {n}",
            email=email.lower() if email else None,
            role=role,
            github_id=(100000 + n) if github_login else None,
            github_login=github_login,
            password_hash=TEST_HASHER.hash(password) if password else None,
            disabled_at=datetime.now(UTC) if disabled else None,
            **fields,
        )
        db.add(user)
        await db.commit()
        return user

    return _make


LoginAs = Callable[..., Awaitable[UserSession]]


@pytest.fixture
def login_as(db: AsyncSession, settings: Settings, client: httpx.AsyncClient) -> LoginAs:
    default_client = client

    async def _login(
        user: User, *, remember: bool = False, client: httpx.AsyncClient | None = None
    ) -> UserSession:
        token, session = await create_session(
            db, user, settings=settings, remember=remember, user_agent="pytest", ip="127.0.0.1"
        )
        await db.commit()
        (client or default_client).cookies.set(SESSION_COOKIE, token)
        return session

    return _login
