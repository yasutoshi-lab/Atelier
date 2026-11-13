"""メールアドレスとパスワードの利用者を作る（GitHub を使わない。#99）。

GitHub の OAuth App を用意しない環境で、最初の管理者やほかの利用者を作るためのコマンド。
DATABASE_URL の DB（マイグレーション済み）に直接書く。ルートの `pnpm user:create` が
DATABASE_URL を組み立て、DB を起こしてマイグレーションしてから、このコマンドを流す。

    cd apps/api
    uv run python -m app.cli.create_user --email me@example.com --name 管理者 --role admin

    --role admin       管理者にする（作るときの既定は user。--update で省けば今の役割のまま）
    --must-change      次のログインでパスワードの変更を求める（ほかの人に渡すとき）
    --update           同じメールアドレスの利用者がいれば、パスワード（と指定した --role）を
                       上書きし、無効化を解く
    --password-stdin   パスワードを標準入力の 1 行目から読む（端末が無いとき）

パスワードは引数には取らない（シェルの履歴に残さない）。端末なら 2 回入力し、決まりは画面と同じ
（12 文字以上。app/core/password.py）。作った利用者は、利用の条件への同意を済ませていない状態になる
（同意を求めるのは GitHub の初回登録だけ）。
"""

from __future__ import annotations

import argparse
import asyncio
import getpass
import sys
from dataclasses import dataclass

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.config import Settings
from app.core.errors import ApiError
from app.core.password import validate_password
from app.db.enums import UserRole
from app.db.models import User
from app.db.session import create_database
from app.service.accounts import revoke_sessions, set_password


class CreateUserError(Exception):
    """利用者を作れない（入力の誤り・重複）。メッセージをそのまま利用者に出す。"""


@dataclass
class Result:
    user: User
    created: bool

    def summary(self) -> str:
        verb = "利用者を作りました" if self.created else "利用者のパスワードを上書きしました"
        return f"{verb}: {self.user.email}（{self.user.role.value}）"


def normalize_email(email: str) -> str:
    value = email.strip().lower()
    if "@" not in value or len(value) > 320:
        raise CreateUserError("メールアドレスの形が正しくありません")
    return value


def check_password(password: str) -> None:
    try:
        validate_password(password)
    except ApiError as err:
        raise CreateUserError(err.message) from None


async def create_user(
    db: AsyncSession,
    *,
    email: str,
    name: str | None,
    password: str,
    role: UserRole | None = None,
    must_change: bool = False,
    update: bool = False,
) -> Result:
    """利用者を作る（`update` なら既にいる利用者のパスワードを上書きする）。commit はしない。

    `role` は、作るときは省けば user。上書きするときは、渡したときだけ変える。
    """
    email = normalize_email(email)
    check_password(password)
    display_name = (name or email.split("@")[0]).strip()[:100]
    if not display_name:
        raise CreateUserError("表示名を入れてください")

    user = await db.scalar(select(User).where(User.email == email))
    if user is not None:
        if not update:
            raise CreateUserError(
                f"{email} の利用者は既にいます。"
                "パスワードを上書きするなら --update を付けてください"
            )
        if role is not None:
            user.role = role
        user.disabled_at = None
        await set_password(db, user, password, must_change=must_change)
        # パスワードを変えたら、ほかの端末のセッションは切る（画面での変更と同じ）
        await revoke_sessions(db, user.id)
        return Result(user, created=False)

    user = User(display_name=display_name, email=email, role=role or UserRole.USER)
    db.add(user)
    await set_password(db, user, password, must_change=must_change)
    return Result(user, created=True)


def read_password(from_stdin: bool) -> str:
    if from_stdin or not sys.stdin.isatty():
        line = sys.stdin.readline()
        return line.rstrip("\r\n")
    first = getpass.getpass("パスワード（12 文字以上）: ")
    check_password(first)
    if getpass.getpass("もう一度: ") != first:
        raise CreateUserError("2 回の入力が一致しません")
    return first


async def run(args: argparse.Namespace, password: str, settings: Settings) -> str:
    assert settings.DATABASE_URL
    database = create_database(settings.DATABASE_URL)
    try:
        async with database.session() as s, s.begin():
            result = await create_user(
                s,
                email=args.email,
                name=args.name,
                password=password,
                role=UserRole(args.role) if args.role else None,
                must_change=args.must_change,
                update=args.update,
            )
            # commit の後は属性が読めない（expire_on_commit）ので、ここで文にしておく
            return result.summary()
    finally:
        await database.dispose()


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(
        prog="create_user",
        description="メールアドレスとパスワードの利用者を作る（GitHub を使わない）",
    )
    p.add_argument("--email", required=True, help="ログインに使うメールアドレス")
    p.add_argument("--name", help="表示名（既定はメールアドレスの @ より前）")
    p.add_argument(
        "--role",
        choices=[r.value for r in UserRole],
        help="作るときの既定は user。--update で省けば今の役割のまま",
    )
    p.add_argument(
        "--must-change", action="store_true", help="次のログインでパスワードの変更を求める"
    )
    p.add_argument("--update", action="store_true", help="既にいれば、パスワードと役割を上書きする")
    p.add_argument("--password-stdin", action="store_true", help="パスワードを標準入力から読む")
    args = p.parse_args(argv)

    settings = Settings()
    if not settings.DATABASE_URL:
        print("DATABASE_URL を設定してください", file=sys.stderr)
        return 2
    try:
        normalize_email(args.email)
        password = read_password(args.password_stdin)
        check_password(password)
        summary = asyncio.run(run(args, password, settings))
    except CreateUserError as err:
        print(f"作れませんでした: {err}", file=sys.stderr)
        return 1
    except (KeyboardInterrupt, EOFError):
        print("\n中断しました", file=sys.stderr)
        return 130
    print(summary, file=sys.stderr)
    return 0


if __name__ == "__main__":
    sys.exit(main())
