"""セッション（Cookie `atelier_session`）の発行と照合（設計 5.4 節）。

- Cookie の値はランダム 32 バイト（URL セーフな base64）。
  DB の sessions.token_hash には SHA-256 を置く
- 期限は最後の操作から SESSION_IDLE_HOURS（通常）か SESSION_REMEMBER_DAYS（このブラウザで保つ）。
  照合のたびに延ばすが、書き込みは前回から EXTEND_INTERVAL 以上空いたときだけ
- 依存: `get_current_session` → `get_current_user` → `require_admin`。ルートでは
  `app.core.deps` の `CurrentSession` / `CurrentUser` / `AdminUser` を使う
"""

import hashlib
import secrets
from datetime import UTC, datetime, timedelta
from typing import Annotated

from fastapi import Depends, Request, Response
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.config import Settings, get_app_settings
from app.core.errors import ApiError
from app.db.enums import UserRole
from app.db.models import User, UserSession
from app.db.session import get_db

SESSION_COOKIE = "atelier_session"
TOKEN_BYTES = 32
# last_used_at / expires_at の書き込みを間引く間隔
EXTEND_INTERVAL = timedelta(minutes=1)


def utcnow() -> datetime:
    return datetime.now(UTC)


def new_token() -> str:
    """Cookie・再設定リンク・招待コードに使うランダムな値。"""
    return secrets.token_urlsafe(TOKEN_BYTES)


def hash_token(token: str) -> str:
    """DB に置く形（SHA-256 の 16 進 64 文字）。token_hash・code_hash の列はこれで引く。"""
    return hashlib.sha256(token.encode()).hexdigest()


def session_lifetime(settings: Settings, remember: bool) -> timedelta:
    if remember:
        return timedelta(days=settings.SESSION_REMEMBER_DAYS)
    return timedelta(hours=settings.SESSION_IDLE_HOURS)


async def create_session(
    db: AsyncSession,
    user: User,
    *,
    settings: Settings,
    remember: bool = False,
    user_agent: str | None = None,
    ip: str | None = None,
) -> tuple[str, UserSession]:
    """セッションを作り、(Cookie に入れる生のトークン, 行) を返す。

    flush まで行う（commit はしない。呼んだ側のトランザクションで残る）。

    ログインの直後なので reauth_at も今にする（本人確認のやり直しを 5 分は省ける）。
    Cookie は `set_session_cookie(response, token, session, settings)` で付ける。
    """
    now = utcnow()
    token = new_token()
    session = UserSession(
        user_id=user.id,
        token_hash=hash_token(token),
        remember=remember,
        expires_at=now + session_lifetime(settings, remember),
        last_used_at=now,
        reauth_at=now,
        user_agent=(user_agent or "")[:512] or None,
        ip=ip,
    )
    db.add(session)
    user.last_login_at = now
    await db.flush()
    return token, session


def set_session_cookie(
    response: Response, token: str, session: UserSession, settings: Settings
) -> None:
    """HttpOnly・SameSite=Lax。Secure は COOKIE_SECURE のときだけ。

    通常のセッションはブラウザを閉じると消える Cookie（max_age なし）、
    「このブラウザで保つ」は SESSION_REMEMBER_DAYS の max_age を付ける。
    """
    response.set_cookie(
        SESSION_COOKIE,
        token,
        max_age=int(session_lifetime(settings, True).total_seconds()) if session.remember else None,
        path="/",
        httponly=True,
        samesite="lax",
        secure=settings.COOKIE_SECURE,
    )


def clear_session_cookie(response: Response, settings: Settings) -> None:
    response.delete_cookie(
        SESSION_COOKIE, path="/", httponly=True, samesite="lax", secure=settings.COOKIE_SECURE
    )


async def get_current_session(
    request: Request,
    db: Annotated[AsyncSession, Depends(get_db, scope="function")],
    settings: Annotated[Settings, Depends(get_app_settings)],
) -> UserSession:
    """Cookie からセッションを引き、有効なら期限を延ばして返す。無効なら 401 unauthenticated。

    有効の条件: 行がある・revoked_at が無い・expires_at が未来・利用者が無効化されていない。
    利用者は `request.state.user` にも置く（`get_current_user` が返す）。
    """
    token = request.cookies.get(SESSION_COOKIE)
    if not token:
        raise ApiError.unauthenticated()
    row = (
        await db.execute(
            select(UserSession, User)
            .join(User, User.id == UserSession.user_id)
            .where(UserSession.token_hash == hash_token(token))
        )
    ).one_or_none()
    if row is None:
        raise ApiError.unauthenticated()
    session, user = row
    now = utcnow()
    if session.revoked_at is not None or session.expires_at <= now or user.disabled_at is not None:
        raise ApiError.unauthenticated()

    if now - session.last_used_at >= EXTEND_INTERVAL:
        session.last_used_at = now
        session.expires_at = now + session_lifetime(settings, session.remember)
        await db.flush()

    request.state.session = session
    request.state.user = user
    return session


async def get_current_user(
    request: Request,
    _session: Annotated[UserSession, Depends(get_current_session)],
) -> User:
    return request.state.user


async def require_admin(user: Annotated[User, Depends(get_current_user)]) -> User:
    if user.role != UserRole.ADMIN:
        raise ApiError.forbidden("管理者だけが使えます")
    return user
