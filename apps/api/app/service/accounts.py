"""利用者のパスワード・セッション・再設定リンクの操作（auth・me・admin が共有する）。"""

import uuid
from datetime import timedelta

from sqlalchemy import update
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.password import hash_password
from app.core.security import hash_token, new_token, utcnow
from app.db.enums import ResetIssuedBy, ResetTokenKind
from app.db.models import PasswordResetToken, User, UserSession

RESET_LINK_LIFETIME = timedelta(hours=1)
# 管理者の一時パスワードの記録の期限（password_reset_tokens の行。照合には使わない）
TEMP_PASSWORD_RECORD = timedelta(days=7)


async def set_password(
    db: AsyncSession, user: User, password: str, *, must_change: bool = False
) -> None:
    user.password_hash = hash_password(password)
    user.password_changed_at = utcnow()
    user.must_change_password = must_change
    await db.flush()


async def revoke_sessions(
    db: AsyncSession, user_id: uuid.UUID, *, keep: uuid.UUID | None = None
) -> int:
    """利用者の切れていないセッションを切る（`keep` は残す）。切った数を返す。"""
    stmt = (
        update(UserSession)
        .where(UserSession.user_id == user_id, UserSession.revoked_at.is_(None))
        .values(revoked_at=utcnow())
        .execution_options(synchronize_session="fetch")
    )
    if keep is not None:
        stmt = stmt.where(UserSession.id != keep)
    result = await db.execute(stmt)
    return result.rowcount or 0  # type: ignore[attr-defined]


async def issue_reset_link(
    db: AsyncSession,
    user: User,
    *,
    issued_by: ResetIssuedBy,
    issued_by_user_id: uuid.UUID | None = None,
) -> str:
    """再設定リンクのトークン（1 時間・1 回）を作り、生の値を返す。
    画面の URL は `/password/reset/<token>`。"""
    token = new_token()
    db.add(
        PasswordResetToken(
            user_id=user.id,
            kind=ResetTokenKind.RESET_LINK,
            token_hash=hash_token(token),
            expires_at=utcnow() + RESET_LINK_LIFETIME,
            issued_by=issued_by,
            issued_by_user_id=issued_by_user_id,
        )
    )
    await db.flush()
    return token


async def invalidate_reset_tokens(db: AsyncSession, user_id: uuid.UUID) -> None:
    await db.execute(
        update(PasswordResetToken)
        .where(PasswordResetToken.user_id == user_id, PasswordResetToken.used_at.is_(None))
        .values(used_at=utcnow())
        .execution_options(synchronize_session=False)
    )
