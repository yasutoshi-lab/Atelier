"""管理者の口（設計 7 節の /api/admin の利用者・許可一覧・招待。ui-requirements 4.8 節）。

すべて AdminUser（ログインしていなければ 401、管理者でなければ 403 `forbidden`）。
待ち行列・使用量・サーバー（/api/admin/queue・usage・settings・server）は Phase 3 以降。
"""

import secrets
import uuid
from datetime import datetime, timedelta
from typing import Literal

from fastapi import APIRouter, Response
from pydantic import BaseModel, Field, field_validator
from sqlalchemy import func, select
from sqlalchemy.orm import aliased

from app.core.deps import AdminUser, AppSettings, DbSession
from app.core.errors import ApiError
from app.core.security import hash_token, utcnow
from app.db.base import new_id
from app.db.enums import ResetIssuedBy, ResetTokenKind, UserRole
from app.db.models import AllowlistEntry, Invite, PasswordResetToken, User
from app.router._oauth import page_url
from app.router._schemas import UserOut, user_out
from app.service.accounts import (
    TEMP_PASSWORD_RECORD,
    invalidate_reset_tokens,
    issue_reset_link,
    revoke_sessions,
    set_password,
)
from app.service.login import (
    add_to_allowlist,
    clear_failures,
    failure_key,
    invite_code,
    invite_usable,
    is_admin_login,
    normalize_login,
    still_permitted,
)
from app.service.usage import count_usage, user_usage

router = APIRouter(prefix="/api/admin", tags=["admin"])

GITHUB_LOGIN_PATTERN = r"^[A-Za-z0-9](?:[A-Za-z0-9-]{0,37}[A-Za-z0-9])?$"


class Actor(BaseModel):
    id: uuid.UUID
    display_name: str


async def _actors(db: DbSession, ids: set[uuid.UUID | None]) -> dict[uuid.UUID, Actor]:
    ids_ = {i for i in ids if i is not None}
    if not ids_:
        return {}
    rows = (await db.execute(select(User.id, User.display_name).where(User.id.in_(ids_)))).all()
    return {r.id: Actor(id=r.id, display_name=r.display_name) for r in rows}


# ---------------------------------------------------------------- 利用者


class AdminUserRow(UserOut):
    # 今日の生成・編集の枚数（日本時間。app/service/usage.py）
    usage_today: int
    disabled_at: datetime | None


class UserList(BaseModel):
    users: list[AdminUserRow]


def _row(user: User, usage_today: int = 0) -> AdminUserRow:
    return AdminUserRow(
        **user_out(user).model_dump(), usage_today=usage_today, disabled_at=user.disabled_at
    )


@router.get("/users")
async def list_users(_: AdminUser, db: DbSession) -> UserList:
    users = (await db.scalars(select(User).order_by(User.created_at))).all()
    usage = await count_usage(db, [u.id for u in users])
    return UserList(users=[_row(u, usage[u.id].today if u.id in usage else 0) for u in users])


class UserPatch(BaseModel):
    role: UserRole | None = None
    # true で無効化（ログインを止め、セッションを切る。ライブラリは残す）。false で戻す
    disabled: bool | None = None


@router.patch("/users/{user_id}")
async def patch_user(
    user_id: uuid.UUID, body: UserPatch, admin: AdminUser, db: DbSession
) -> AdminUserRow:
    """自分の役割と無効化は変えられない（409 `cannot_change_self`）。

    管理者がいなくならないようにするため。"""
    user = await db.get(User, user_id)
    if user is None:
        raise ApiError.not_found("利用者が見つかりません")
    if user.id == admin.id and (
        (body.role is not None and body.role != user.role) or body.disabled
    ):
        raise ApiError(409, "cannot_change_self", "自分の役割と無効化は変えられません")
    if body.role is not None:
        user.role = body.role
    if body.disabled is True and user.disabled_at is None:
        user.disabled_at = utcnow()
        await revoke_sessions(db, user.id)
    elif body.disabled is False:
        user.disabled_at = None
    await db.flush()
    return _row(user, (await user_usage(db, user.id)).today)


class PasswordResetIn(BaseModel):
    # temp_password: 一時パスワード（次のログインで変更を求める）
    # reset_link: 再設定リンク（1 時間）
    kind: Literal["temp_password", "reset_link"] = "temp_password"


class PasswordResetOut(BaseModel):
    kind: str
    # どちらか一方。画面に 1 度だけ出す（サーバーには残らない）
    temp_password: str | None = None
    reset_url: str | None = None
    expires_at: datetime | None = None


@router.post("/users/{user_id}/password-reset")
async def reset_user_password(
    user_id: uuid.UUID,
    admin: AdminUser,
    db: DbSession,
    settings: AppSettings,
    body: PasswordResetIn | None = None,
) -> PasswordResetOut:
    """パスワードのログインにはメールアドレスが要るので、無い利用者は 409 `email_required`。
    一時パスワードを発行すると、その人のセッションと未使用の再設定リンクは切る。"""
    body = body or PasswordResetIn()
    user = await db.get(User, user_id)
    if user is None:
        raise ApiError.not_found("利用者が見つかりません")
    if not user.email:
        raise ApiError(409, "email_required", "メールアドレスの無い利用者です")
    if body.kind == "reset_link":
        token = await issue_reset_link(
            db, user, issued_by=ResetIssuedBy.ADMIN, issued_by_user_id=admin.id
        )
        row = await db.scalar(
            select(PasswordResetToken).where(PasswordResetToken.token_hash == hash_token(token))
        )
        return PasswordResetOut(
            kind=body.kind,
            reset_url=page_url(settings, f"/password/reset/{token}"),
            expires_at=row.expires_at if row else None,
        )

    temp = secrets.token_urlsafe(12)  # 16 文字
    await invalidate_reset_tokens(db, user.id)
    await set_password(db, user, temp, must_change=True)
    db.add(
        PasswordResetToken(
            user_id=user.id,
            kind=ResetTokenKind.TEMP_PASSWORD,
            token_hash=hash_token(temp),
            expires_at=utcnow() + TEMP_PASSWORD_RECORD,
            issued_by=ResetIssuedBy.ADMIN,
            issued_by_user_id=admin.id,
        )
    )
    if user.id != admin.id:
        await revoke_sessions(db, user.id)
    await clear_failures(db, failure_key(user.email))
    return PasswordResetOut(kind=body.kind, temp_password=temp)


# ---------------------------------------------------------------- 許可一覧


class AllowlistRow(BaseModel):
    github_login: str
    note: str | None
    added_by: Actor | None
    created_at: datetime


class Allowlist(BaseModel):
    entries: list[AllowlistRow]


class AllowlistIn(BaseModel):
    github_login: str = Field(pattern=GITHUB_LOGIN_PATTERN)
    note: str | None = Field(default=None, max_length=500)


@router.get("/allowlist")
async def list_allowlist(_: AdminUser, db: DbSession) -> Allowlist:
    rows = (await db.scalars(select(AllowlistEntry).order_by(AllowlistEntry.github_login))).all()
    actors = await _actors(db, {r.added_by for r in rows})
    return Allowlist(
        entries=[
            AllowlistRow(
                github_login=r.github_login,
                note=r.note,
                added_by=actors.get(r.added_by) if r.added_by else None,
                created_at=r.created_at,
            )
            for r in rows
        ]
    )


@router.post("/allowlist", status_code=201)
async def add_allowlist(body: AllowlistIn, admin: AdminUser, db: DbSession) -> AllowlistRow:
    entry = await add_to_allowlist(db, body.github_login, added_by=admin.id, note=body.note)
    if entry is None:
        raise ApiError(409, "already_exists", "このユーザー名は登録済みです")
    return AllowlistRow(
        github_login=entry.github_login,
        note=entry.note,
        added_by=Actor(id=admin.id, display_name=admin.display_name),
        created_at=entry.created_at,
    )


@router.delete("/allowlist/{login}", status_code=204)
async def remove_allowlist(
    login: str, _: AdminUser, db: DbSession, settings: AppSettings
) -> Response:
    """外す。その GitHub の利用者がほかの理由（管理者・Organization）でも入れなければ、
    セッションを切る（ui-requirements 4.3 節「外された人は、次の確認でセッションが切れる」）。"""
    entry = await db.scalar(
        select(AllowlistEntry).where(AllowlistEntry.github_login == normalize_login(login))
    )
    if entry is None:
        raise ApiError.not_found("許可一覧にありません")
    await db.delete(entry)
    await db.flush()
    users = (
        await db.scalars(select(User).where(func.lower(User.github_login) == entry.github_login))
    ).all()
    for user in users:
        if not is_admin_login(settings, user.github_login) and not await still_permitted(
            db, settings, user
        ):
            await revoke_sessions(db, user.id)
    return Response(status_code=204)


# ---------------------------------------------------------------- 招待


class InviteRow(BaseModel):
    id: uuid.UUID
    # 画面の URL（{app_origin}/invite/<code>。app/config.py）と code
    url: str
    code: str
    expires_at: datetime
    max_uses: int
    used_count: int
    remaining: int
    # active / expired / revoked / used_up
    status: str
    note: str | None
    created_by: Actor | None
    created_at: datetime


class InviteList(BaseModel):
    invites: list[InviteRow]


class InviteIn(BaseModel):
    expires_in_days: int = Field(default=7, ge=1, le=90)
    max_uses: int = Field(default=1, ge=1, le=1000)
    note: str | None = Field(default=None, max_length=500)

    @field_validator("note")
    @classmethod
    def _strip(cls, value: str | None) -> str | None:
        return value.strip() or None if value else None


def _invite_status(invite: Invite) -> str:
    if invite.revoked_at is not None:
        return "revoked"
    if invite.used_count >= invite.max_uses:
        return "used_up"
    if not invite_usable(invite):
        return "expired"
    return "active"


def _invite_row(settings: AppSettings, invite: Invite, actor: Actor | None) -> InviteRow:
    code = invite_code(settings, invite.id)
    return InviteRow(
        id=invite.id,
        url=page_url(settings, f"/invite/{code}"),
        code=code,
        expires_at=invite.expires_at,
        max_uses=invite.max_uses,
        used_count=invite.used_count,
        remaining=max(invite.max_uses - invite.used_count, 0),
        status=_invite_status(invite),
        note=invite.note,
        created_by=actor,
        created_at=invite.created_at,
    )


@router.get("/invites")
async def list_invites(_: AdminUser, db: DbSession, settings: AppSettings) -> InviteList:
    """新しい順。失効・期限切れ・使い切りも status つきで返す。"""
    creator = aliased(User)
    rows = (
        await db.execute(
            select(Invite, creator.display_name)
            .outerjoin(creator, creator.id == Invite.created_by)
            .order_by(Invite.created_at.desc())
        )
    ).all()
    return InviteList(
        invites=[
            _invite_row(
                settings, inv, Actor(id=inv.created_by, display_name=name) if name else None
            )
            for inv, name in rows
        ]
    )


@router.post("/invites", status_code=201)
async def create_invite(
    body: InviteIn, admin: AdminUser, db: DbSession, settings: AppSettings
) -> InviteRow:
    # code は id から作る（invite_code）ので、id を先に決める
    invite_id = new_id()
    invite = Invite(
        id=invite_id,
        code_hash=hash_token(invite_code(settings, invite_id)),
        created_by=admin.id,
        expires_at=utcnow() + timedelta(days=body.expires_in_days),
        max_uses=body.max_uses,
        note=body.note,
    )
    db.add(invite)
    await db.flush()
    return _invite_row(settings, invite, Actor(id=admin.id, display_name=admin.display_name))


@router.delete("/invites/{invite_id}", status_code=204)
async def revoke_invite(invite_id: uuid.UUID, _: AdminUser, db: DbSession) -> Response:
    invite = await db.get(Invite, invite_id)
    if invite is None:
        raise ApiError.not_found("招待が見つかりません")
    if invite.revoked_at is None:
        invite.revoked_at = utcnow()
    return Response(status_code=204)
