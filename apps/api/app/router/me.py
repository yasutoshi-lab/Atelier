"""自分の情報・アカウント・セッション・設定（設計 7 節の /api/me*、ui-requirements 4.5・4.6 節）。

本人確認のやり直し（`reauth_at` が 5 分以内でなければ 403 `reauth_required`）が要る口:
メールアドレスの変更・パスワードの設定（今のパスワードを入れる変更は、それ自体を確認とみなす）・
GitHub 連携の解除・セッションの一括取り消し（revoke-others・revoke-all）。
"""

import json
import uuid
from datetime import datetime
from typing import Any

from fastapi import APIRouter, Response
from pydantic import BaseModel, Field, field_validator
from sqlalchemy import select

from app.core.deps import AppSettings, CurrentSession, CurrentUser, DbSession
from app.core.errors import ApiError
from app.core.password import validate_password, verify_password
from app.core.security import clear_session_cookie, utcnow
from app.db.enums import UserRole
from app.db.models import User, UserSession
from app.router._oauth import safe_next, set_oauth_cookie
from app.router._schemas import (
    Ok,
    SessionInfo,
    UserOut,
    describe_device,
    invalid_field,
    session_info,
    user_out,
)
from app.router.auth import GitHub, begin_oauth
from app.service.accounts import revoke_sessions, set_password
from app.service.login import (
    clear_failures,
    failure_key,
    is_locked,
    record_failure,
    require_recent_reauth,
)
from app.service.usage import user_usage

router = APIRouter(prefix="/api/me", tags=["me"])

SETTINGS_MAX_BYTES = 16 * 1024
EMAIL_IN_USE = "このメールアドレスはほかの利用者が使っています"


class Usage(BaseModel):
    # 今日・今週の生成・編集の枚数（日本時間の 0:00・月曜 0:00 から。app/service/usage.py）。
    # 上限は null なら「上限なし」
    today: int
    week: int
    daily_limit: int | None
    weekly_limit: int | None


class MeResponse(BaseModel):
    user: UserOut
    role: UserRole
    session: SessionInfo
    usage: Usage


@router.get("")
async def get_me(user: CurrentUser, session: CurrentSession, db: DbSession) -> MeResponse:
    count = await user_usage(db, user.id)
    return MeResponse(
        user=user_out(user),
        role=user.role,
        session=session_info(session),
        usage=Usage(
            today=count.today,
            week=count.week,
            daily_limit=user.daily_limit,
            weekly_limit=user.weekly_limit,
        ),
    )


class MePatch(BaseModel):
    display_name: str | None = Field(default=None, min_length=1, max_length=100)
    # パスワードのログインに使う。変えるには本人確認のやり直しが要る。null で消す
    email: str | None = Field(default=None, max_length=320)

    @field_validator("display_name")
    @classmethod
    def _strip(cls, value: str | None) -> str | None:
        if value is not None and not value.strip():
            raise ValueError("表示名を入れてください")
        return value.strip() if value else value


@router.patch("")
async def patch_me(
    body: MePatch, user: CurrentUser, session: CurrentSession, db: DbSession
) -> MeResponse:
    if body.display_name is not None:
        user.display_name = body.display_name
    if "email" in body.model_fields_set:
        email = body.email.strip().lower() if body.email else None
        if email != user.email:
            require_recent_reauth(session, user)
            if email is None and user.password_hash is not None:
                raise ApiError(
                    409, "email_required", "パスワードでログインするにはメールアドレスが要ります"
                )
            if email is not None:
                if "@" not in email:
                    raise invalid_field("email", "メールアドレスの形が正しくありません")
                taken = await db.scalar(
                    select(User.id).where(User.email == email, User.id != user.id)
                )
                if taken is not None:
                    raise ApiError(409, "email_in_use", EMAIL_IN_USE)
            user.email = email
    await db.flush()
    return await get_me(user, session, db)


# ---------------------------------------------------------------- パスワード


class PasswordIn(BaseModel):
    # パスワードを設定済みなら必須。設定していなければ（GitHub の人の初回）本人確認のやり直しが要る
    current_password: str | None = Field(default=None, max_length=1024)
    new_password: str
    revoke_other_sessions: bool = False


@router.post("/password")
async def change_password(
    body: PasswordIn, user: CurrentUser, session: CurrentSession, db: DbSession
) -> Ok:
    """パスワードの設定・変更。今のパスワードが違えば 401 `invalid_credentials`。
    メールアドレスが無ければ 409 `email_required`（パスワードのログインはメールで行うため）。"""
    if user.password_hash is not None:
        if not body.current_password:
            raise invalid_field("current_password", "今のパスワードを入れてください")
        key = failure_key(user.email or f"user:{user.id}")
        if await is_locked(db, key) or not verify_password(
            user.password_hash, body.current_password
        ):
            await record_failure(db, key)
            await db.commit()
            raise ApiError(401, "invalid_credentials", "今のパスワードが違います")
        await clear_failures(db, key)
        session.reauth_at = utcnow()
    else:
        require_recent_reauth(session, user)
    if not user.email:
        raise ApiError(
            409, "email_required", "パスワードを設定する前に、メールアドレスを登録してください"
        )
    validate_password(body.new_password, "new_password")
    await set_password(db, user, body.new_password)
    if body.revoke_other_sessions:
        await revoke_sessions(db, user.id, keep=session.id)
    return Ok()


# ---------------------------------------------------------------- GitHub


class AuthorizeUrl(BaseModel):
    # 画面はここへ移る（location.href）。戻り先は next（既定 /account）に result=... が付く
    authorize_url: str


class GitHubStartIn(BaseModel):
    next: str | None = None


async def _start(
    mode: str,
    body: GitHubStartIn | None,
    user: User,
    response: Response,
    db: DbSession,
    settings: AppSettings,
    github: GitHub,
) -> AuthorizeUrl:
    if not github.configured:
        raise ApiError(503, "github_not_configured", "GitHub の OAuth App が設定されていません")
    url, cookie = await begin_oauth(
        db,
        settings,
        github,
        mode=mode,
        next_path=safe_next(body.next if body else None, "/account"),
        user_id=user.id,
    )
    set_oauth_cookie(response, settings, cookie)
    return AuthorizeUrl(authorize_url=url)


@router.post("/github/link")
async def github_link(
    user: CurrentUser,
    response: Response,
    db: DbSession,
    settings: AppSettings,
    github: GitHub,
    body: GitHubStartIn | None = None,
) -> AuthorizeUrl:
    """パスワードのアカウントに GitHub を連携する（GitHub の認可を通す）。
    同じメールアドレスでも自動では連携しない。"""
    if user.github_id is not None:
        raise ApiError(409, "already_linked", "GitHub は連携済みです")
    return await _start("link", body, user, response, db, settings, github)


@router.post("/github/refresh")
async def github_refresh(
    user: CurrentUser,
    response: Response,
    db: DbSession,
    settings: AppSettings,
    github: GitHub,
    body: GitHubStartIn | None = None,
) -> AuthorizeUrl:
    """GitHub の情報（アバター・名前・ユーザー名）を取り直す。表示名も GitHub の名前にする。"""
    if user.github_id is None:
        raise ApiError(409, "not_linked", "GitHub を連携していません")
    return await _start("refresh", body, user, response, db, settings, github)


@router.delete("/github")
async def github_unlink(user: CurrentUser, session: CurrentSession, db: DbSession) -> MeResponse:
    """連携を外す。外せるのはパスワードを設定している人だけ（409 `password_required`）。"""
    if user.github_id is None:
        raise ApiError(409, "not_linked", "GitHub を連携していません")
    if user.password_hash is None or not user.email:
        raise ApiError(
            409, "password_required", "連携を外す前に、メールアドレスとパスワードを設定してください"
        )
    require_recent_reauth(session, user)
    user.github_id = None
    user.github_login = None
    user.github_avatar_url = None
    await db.flush()
    return await get_me(user, session, db)


# ---------------------------------------------------------------- セッション


class SessionRow(BaseModel):
    id: uuid.UUID
    current: bool
    # 「Chrome · macOS」の形
    device: str
    user_agent: str | None
    ip: str | None
    remember: bool
    created_at: datetime
    last_used_at: datetime
    expires_at: datetime


class SessionList(BaseModel):
    sessions: list[SessionRow]


@router.get("/sessions")
async def list_sessions(user: CurrentUser, session: CurrentSession, db: DbSession) -> SessionList:
    """切れていないセッション（最後に使った順）。"""
    rows = (
        await db.scalars(
            select(UserSession)
            .where(
                UserSession.user_id == user.id,
                UserSession.revoked_at.is_(None),
                UserSession.expires_at > utcnow(),
            )
            .order_by(UserSession.last_used_at.desc())
        )
    ).all()
    return SessionList(
        sessions=[
            SessionRow(
                id=s.id,
                current=s.id == session.id,
                device=describe_device(s.user_agent),
                user_agent=s.user_agent,
                ip=s.ip,
                remember=s.remember,
                created_at=s.created_at,
                last_used_at=s.last_used_at,
                expires_at=s.expires_at,
            )
            for s in rows
        ]
    )


class Revoked(BaseModel):
    revoked: int
    # 今のセッションも切ったか（true なら画面はログインへ）
    signed_out: bool


@router.delete("/sessions/{session_id}")
async def revoke_one(
    session_id: uuid.UUID,
    user: CurrentUser,
    session: CurrentSession,
    db: DbSession,
    settings: AppSettings,
    response: Response,
) -> Revoked:
    """1 つ切る（本人確認のやり直しは要らない）。自分のでなければ 404。"""
    target = await db.scalar(
        select(UserSession).where(
            UserSession.id == session_id,
            UserSession.user_id == user.id,
            UserSession.revoked_at.is_(None),
        )
    )
    if target is None:
        raise ApiError.not_found("セッションが見つかりません")
    target.revoked_at = utcnow()
    current = target.id == session.id
    if current:
        clear_session_cookie(response, settings)
    return Revoked(revoked=1, signed_out=current)


@router.post("/sessions/revoke-others")
async def revoke_others(user: CurrentUser, session: CurrentSession, db: DbSession) -> Revoked:
    require_recent_reauth(session, user)
    count = await revoke_sessions(db, user.id, keep=session.id)
    return Revoked(revoked=count, signed_out=False)


@router.post("/sessions/revoke-all")
async def revoke_all(
    user: CurrentUser,
    session: CurrentSession,
    db: DbSession,
    settings: AppSettings,
    response: Response,
) -> Revoked:
    require_recent_reauth(session, user)
    count = await revoke_sessions(db, user.id)
    clear_session_cookie(response, settings)
    return Revoked(revoked=count, signed_out=True)


# ---------------------------------------------------------------- 設定


class SettingsBody(BaseModel):
    """テーマ・既定値・通知など（形は画面が決める。JSON のオブジェクトで 16 KB まで）。"""

    settings: dict[str, Any]


@router.get("/settings")
async def get_settings(user: CurrentUser) -> SettingsBody:
    return SettingsBody(settings=user.settings or {})


@router.put("/settings")
async def put_settings(body: SettingsBody, user: CurrentUser, db: DbSession) -> SettingsBody:
    """丸ごと置き換える（足したいときは GET した値に混ぜて送る）。"""
    size = len(json.dumps(body.settings, ensure_ascii=False).encode())
    if size > SETTINGS_MAX_BYTES:
        raise ApiError(413, "too_large", f"設定は {SETTINGS_MAX_BYTES} バイトまでです")
    user.settings = body.settings
    await db.flush()
    return SettingsBody(settings=user.settings)
