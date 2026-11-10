"""DATABASE_URL の DB が無ければ作る（起動方法ごとに DB を分ける。#59）。

起動方法（dev・local・container）ごとに DB の名前を変える（`atelier_dev` など）。
同じ Postgres に、起動方法の数だけ DB ができる。DB を作ってからマイグレーションを流す。

    uv run python -m app.db.ensure     # DATABASE_URL を読む。作ったら 1 行知らせる

ホストの起動（scripts/proc.mjs の prepareDb）とコンテナの api（docker/Dockerfile.api）が、
alembic upgrade head の前に流す。
DB を作るには CREATEDB の権限が要る（compose の atelier は superuser）。
"""

from __future__ import annotations

import sys

import psycopg
from psycopg import sql
from sqlalchemy.engine import URL, make_url

# 起動方法ごとに分ける前（#59 より前）の DB の名前
LEGACY_DATABASE = "atelier"


def _admin_conninfo(url: URL) -> str:
    """CREATE DATABASE を流す接続（保守用の postgres DB）。"""
    return url.set(drivername="postgresql", database="postgres").render_as_string(
        hide_password=False
    )


def ensure_database(database_url: str) -> bool:
    """DB が無ければ作る。作ったら True。"""
    url = make_url(database_url)
    name = url.database
    if not name:
        raise ValueError("DATABASE_URL に DB の名前がありません")
    with psycopg.connect(_admin_conninfo(url), autocommit=True) as conn:
        exists = conn.execute("SELECT 1 FROM pg_database WHERE datname = %s", (name,)).fetchone()
        if exists:
            return False
        conn.execute(
            sql.SQL("CREATE DATABASE {} OWNER {}").format(
                sql.Identifier(name), sql.Identifier(url.username or "atelier")
            )
        )
        return True


def legacy_database_in_use(database_url: str, legacy: str = LEGACY_DATABASE) -> bool:
    """#59 より前の DB（`atelier`）に利用者が残っているか。移す手順を案内するために見る。"""
    url = make_url(database_url)
    if url.database == legacy:
        return False
    try:
        with psycopg.connect(
            url.set(drivername="postgresql", database=legacy).render_as_string(hide_password=False)
        ) as conn:
            row = conn.execute("SELECT to_regclass('public.users') IS NOT NULL").fetchone()
            if not row or not row[0]:
                return False
            count = conn.execute("SELECT count(*) FROM users").fetchone()
            return bool(count and count[0])
    except psycopg.OperationalError:
        # DB が無い（新しく作ったボリューム）
        return False


def main() -> int:
    from app.config import Settings

    database_url = Settings().DATABASE_URL
    if not database_url:
        print("DATABASE_URL がありません", file=sys.stderr)
        return 2
    name = make_url(database_url).database
    if ensure_database(database_url):
        print(f"DB {name} を作りました")
        if legacy_database_in_use(database_url):
            print(
                f"以前の DB（{LEGACY_DATABASE}）にデータが残っています。"
                "起動方法ごとに分ける前のデータです。移す手順は doc/setup.md の"
                "「起動方法ごとのデータ」にあります"
            )
    else:
        print(f"DB {name} はあります")
    return 0


if __name__ == "__main__":
    sys.exit(main())
