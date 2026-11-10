"""ログインできる人の判定・失敗の制限・本人確認のやり直し（設計 5.4 節、ui-requirements 4.3 節）。

## ログインできる人（GitHub）

上から順に見て、どれかに当たれば可（`decide_access`）:

1. 管理者: `ADMIN_GITHUB_LOGIN` のユーザー名、または role=admin の既存の利用者。
   許可一覧が空でも入れる（最初の管理者が許可一覧を作るため）。許可一覧が空で招待も
   Organization も無ければ、入れるのはこの人だけになる
2. 許可一覧（`allowlist`。ユーザー名は小文字で比べる）
3. 招待（`/invite/{code}` から始めたログインだけ。期限内・失効していない・残り回数がある）。
   使うと `used_count` を 1 つ増やし、そのユーザー名を許可一覧に足す（次のログインからは
   許可一覧で通る）
4. Organization（DB の settings の `github_org`、無ければ環境変数 `GITHUB_ORG`）。
   `GET /orgs/{org}/members/{user}` が 204 なら可

無効化（`users.disabled_at`）は許可とは別で、判定より先に見る（ルート側）。

## 確かめ直し（`still_permitted`）

セッションの延長（POST /api/auth/extend）とパスワードのログインで使う。GitHub のトークンは
持っていないので、管理者・許可一覧・GitHub を連携していない人（パスワードだけ）は可、
Organization を設定しているときは前回のログインの確認を信じて可とする。
許可一覧から外したときは、その人のセッションを admin の口が切る。
"""

import base64
import uuid
from collections.abc import Awaitable, Callable
from datetime import timedelta
from enum import StrEnum

from sqlalchemy import delete, func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.config import Settings
from app.core.errors import ApiError
from app.core.security import hash_token, utcnow
from app.core.signing import mac
from app.db.enums import UserRole
from app.db.models import AllowlistEntry, Invite, LoginFailure, ServerSetting, User, UserSession

FAILURE_LIMIT = 10
FAILURE_WINDOW = timedelta(minutes=15)
REAUTH_WINDOW = timedelta(minutes=5)
GITHUB_ORG_KEY = "github_org"


class Access(StrEnum):
    """ログインを許した理由。初回登録の画面に出す（「許可一覧に登録済み」など）。"""

    ADMIN = "admin"
    ALLOWLIST = "allowlist"
    INVITE = "invite"
    ORG = "org"


def normalize_login(login: str) -> str:
    return login.strip().lower()


def is_admin_login(settings: Settings, login: str | None) -> bool:
    admin = normalize_login(settings.ADMIN_GITHUB_LOGIN)
    return bool(admin and login and normalize_login(login) == admin)


async def github_org(db: AsyncSession, settings: Settings) -> str:
    value = await db.scalar(select(ServerSetting.value).where(ServerSetting.key == GITHUB_ORG_KEY))
    if isinstance(value, str):
        return value.strip()
    return settings.GITHUB_ORG.strip()


async def on_allowlist(db: AsyncSession, login: str | None) -> bool:
    if not login:
        return False
    found = await db.scalar(
        select(AllowlistEntry.id).where(AllowlistEntry.github_login == normalize_login(login))
    )
    return found is not None


# ---------------------------------------------------------------- 招待


def invite_code(settings: Settings, invite_id: uuid.UUID) -> str:
    """招待の id から作るコード（SESSION_SECRET の HMAC）。DB には `hash_token(code)` を置く。

    id から作り直せるので、管理者の一覧に何度でもリンクを出せる。SESSION_SECRET を変えると
    それまでの招待リンクは使えなくなる。
    """
    digest = mac(settings, "invite", str(invite_id))
    return base64.urlsafe_b64encode(digest).rstrip(b"=").decode()[:32]


def invite_usable(invite: Invite) -> bool:
    return (
        invite.revoked_at is None
        and invite.expires_at > utcnow()
        and invite.used_count < invite.max_uses
    )


async def find_invite(
    db: AsyncSession, code: str | None, *, for_update: bool = False
) -> Invite | None:
    """使える招待だけ返す（無い・期限切れ・失効・使い切りは None）。"""
    if not code or len(code) > 128:
        return None
    stmt = select(Invite).where(Invite.code_hash == hash_token(code))
    if for_update:
        stmt = stmt.with_for_update()
    invite = await db.scalar(stmt)
    return invite if invite is not None and invite_usable(invite) else None


async def use_invite(db: AsyncSession, invite_id: uuid.UUID, login: str) -> bool:
    """招待を 1 回使い、ユーザー名を許可一覧に足す。使えなければ False。"""
    invite = await db.scalar(select(Invite).where(Invite.id == invite_id).with_for_update())
    if invite is None or not invite_usable(invite):
        return False
    invite.used_count += 1
    await add_to_allowlist(db, login, added_by=invite.created_by, note="招待リンクから登録")
    return True


async def add_to_allowlist(
    db: AsyncSession, login: str, *, added_by: uuid.UUID | None, note: str | None
) -> AllowlistEntry | None:
    """足した行を返す。もうあれば None。"""
    login = normalize_login(login)
    if await on_allowlist(db, login):
        return None
    entry = AllowlistEntry(github_login=login, added_by=added_by, note=note)
    db.add(entry)
    await db.flush()
    return entry


# ---------------------------------------------------------------- 判定


async def decide_access(
    db: AsyncSession,
    settings: Settings,
    login: str,
    *,
    user: User | None,
    invite_code: str | None,
    org_member: Callable[[str], Awaitable[bool]],
) -> tuple[Access | None, Invite | None]:
    """(許した理由, 使う招待)。どれにも当たらなければ (None, None)。

    `org_member(org)` は GitHub に所属を問い合わせる関数（GitHubUnavailable を投げうる）。
    """
    if is_admin_login(settings, login) or (user is not None and user.role == UserRole.ADMIN):
        return Access.ADMIN, None
    if await on_allowlist(db, login):
        return Access.ALLOWLIST, None
    invite = await find_invite(db, invite_code)
    if invite is not None:
        return Access.INVITE, invite
    org = await github_org(db, settings)
    if org and await org_member(org):
        return Access.ORG, None
    return None, None


async def still_permitted(db: AsyncSession, settings: Settings, user: User) -> bool:
    """延長・パスワードのログインでの確かめ直し（モジュールの docstring）。"""
    if user.disabled_at is not None:
        return False
    if user.role == UserRole.ADMIN or user.github_id is None:
        return True
    if is_admin_login(settings, user.github_login) or await on_allowlist(db, user.github_login):
        return True
    return bool(await github_org(db, settings))


# ---------------------------------------------------------------- 失敗の制限


def failure_key(email: str) -> str:
    return email.strip().lower()[:320]


async def is_locked(db: AsyncSession, key: str) -> bool:
    """直近 15 分の失敗が 10 回以上なら止める。"""
    count = await db.scalar(
        select(func.count())
        .select_from(LoginFailure)
        .where(LoginFailure.email == key, LoginFailure.failed_at > utcnow() - FAILURE_WINDOW)
    )
    return (count or 0) >= FAILURE_LIMIT


async def record_failure(db: AsyncSession, key: str) -> None:
    now = utcnow()
    # 判定に使わない古い行は、同じ宛先の失敗のついでに消す
    await db.execute(
        delete(LoginFailure).where(
            LoginFailure.email == key, LoginFailure.failed_at < now - timedelta(days=1)
        )
    )
    db.add(LoginFailure(email=key, failed_at=now))
    await db.flush()


async def clear_failures(db: AsyncSession, key: str) -> None:
    await db.execute(delete(LoginFailure).where(LoginFailure.email == key))


# ---------------------------------------------------------------- 本人確認のやり直し


def reauth_methods(user: User) -> list[str]:
    methods = []
    if user.github_id is not None:
        methods.append("github")
    if user.password_hash is not None:
        methods.append("password")
    return methods


def require_recent_reauth(session: UserSession, user: User) -> None:
    """`reauth_at` が 5 分以内でなければ 403 `reauth_required`（`methods` に確かめ方）。

    確かめ方: GitHub は `GET /api/auth/github/start?reauth=1&next=...`、
    パスワードは `POST /api/auth/reauth`。
    """
    if session.reauth_at is not None and utcnow() - session.reauth_at <= REAUTH_WINDOW:
        return
    raise ApiError(
        403,
        "reauth_required",
        "この操作の前に、もう一度本人確認をしてください",
        extra={"methods": reauth_methods(user)},
    )
