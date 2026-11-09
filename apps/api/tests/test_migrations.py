"""Alembic: upgrade head → downgrade base → upgrade head が通り、モデルとずれていない。"""

import asyncio

import psycopg
from alembic import command
from sqlalchemy.engine import make_url

from tests.conftest import alembic_config, drop_database, recreate_database


def _tables(url: str) -> set[str]:
    conninfo = make_url(url).set(drivername="postgresql").render_as_string(hide_password=False)
    with psycopg.connect(conninfo) as conn:
        rows = conn.execute(
            "SELECT tablename FROM pg_tables WHERE schemaname = 'public'"
        ).fetchall()
    return {r[0] for r in rows} - {"alembic_version"}


EXPECTED = {
    "users",
    "sessions",
    "login_failures",
    "password_reset_tokens",
    "allowlist",
    "invites",
    "jobs",
    "images",
    "image_refs",
    "descriptions",
    "translations",
    "settings",
}


async def test_upgrade_downgrade_upgrade(database_url: str) -> None:
    url = make_url(database_url)
    url = url.set(database=f"{url.database}_mig").render_as_string(hide_password=False)
    cfg = alembic_config(url)
    # env.py は asyncio.run を使うので、イベントループの無いスレッドで流す
    await asyncio.to_thread(recreate_database, url)
    try:
        await asyncio.to_thread(command.upgrade, cfg, "head")
        assert _tables(url) == EXPECTED
        await asyncio.to_thread(command.downgrade, cfg, "base")
        assert _tables(url) == set()
        await asyncio.to_thread(command.upgrade, cfg, "head")
        assert _tables(url) == EXPECTED
        # モデル（Base.metadata）と head が一致する（autogenerate で差分が出ない）
        await asyncio.to_thread(command.check, cfg)
    finally:
        await asyncio.to_thread(drop_database, url)
