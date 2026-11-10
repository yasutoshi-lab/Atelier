"""e2e 用: 利用者とセッションを DB に直接作り、Cookie の値を出す（テスト専用。本番では使わない）。

GitHub のモックを通さずにログイン済みの状態を作る。DATABASE_URL の DB（マイグレーション済み）に
GitHub の利用者（無ければ作る。規約への同意も済みにする）とセッションを作り、
Cookie `atelier_session` の値（生のトークン）を標準出力に 1 行で出す。

    cd apps/api
    DATABASE_URL=postgresql+psycopg://atelier:atelier@127.0.0.1:5432/atelier_dev \\
      uv run python -m tests.seed_session --login e2e-user
    # → 1 行目にトークン。ブラウザ（Playwright）の Cookie に atelier_session=<トークン> を置く

    --role admin       管理者にする（既にいる利用者の役割も変える）
    --remember         「このブラウザで保つ」のセッション（30 日）
    --name "E2E User"  表示名（新しく作るときだけ）

ログは標準エラーに出す（標準出力はトークンだけ）。
"""

from __future__ import annotations

import argparse
import asyncio
import hashlib
import sys
from datetime import UTC, datetime

from sqlalchemy import select

from app.config import Settings
from app.core.security import SESSION_COOKIE, create_session
from app.db.enums import UserRole
from app.db.models import User
from app.db.session import create_database


def github_id_for(login: str) -> int:
    """ログイン名から決まる github_id（本物と重ならないよう 9e15 から上の値）。"""
    digest = int.from_bytes(hashlib.sha256(login.encode()).digest()[:6])
    return 9_000_000_000_000_000 + digest


async def seed(
    login: str, *, role: UserRole, remember: bool, name: str | None, settings: Settings
) -> str:
    assert settings.DATABASE_URL
    database = create_database(settings.DATABASE_URL)
    try:
        async with database.session() as s, s.begin():
            user = await s.scalar(select(User).where(User.github_login == login))
            now = datetime.now(UTC)
            if user is None:
                user = User(
                    display_name=name or login,
                    role=role,
                    github_id=github_id_for(login),
                    github_login=login,
                    agreed_license_at=now,
                    agreed_responsibility_at=now,
                )
                s.add(user)
                await s.flush()
                print(f"利用者を作りました: {login}（{role}）", file=sys.stderr)
            else:
                user.role = role
                user.disabled_at = None
                print(f"既にいる利用者を使います: {login}（{role}）", file=sys.stderr)
            token, _session = await create_session(
                s, user, settings=settings, remember=remember, user_agent="seed_session"
            )
        return token
    finally:
        await database.dispose()


def main() -> None:
    p = argparse.ArgumentParser(description="e2e 用に利用者とセッションを作り、Cookie の値を出す")
    p.add_argument("--login", required=True, help="GitHub のユーザー名（利用者の github_login）")
    p.add_argument("--role", choices=[r.value for r in UserRole], default=UserRole.USER.value)
    p.add_argument("--remember", action="store_true")
    p.add_argument("--name")
    args = p.parse_args()
    settings = Settings()
    if not settings.DATABASE_URL:
        sys.exit("DATABASE_URL を設定してください")
    token = asyncio.run(
        seed(
            args.login.lower(),
            role=UserRole(args.role),
            remember=args.remember,
            name=args.name,
            settings=settings,
        )
    )
    print(f"Cookie: {SESSION_COOKIE}=<下の値>", file=sys.stderr)
    print(token)


if __name__ == "__main__":
    main()
