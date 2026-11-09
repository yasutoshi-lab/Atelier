"""自分の情報（設計 7 節の GET /api/me）。

いまは最小版（利用者とセッションの期限）。使用量・設定・セッション一覧などは Phase 2 が足す。
"""

import uuid
from datetime import datetime

from fastapi import APIRouter
from pydantic import BaseModel

from app.core.deps import CurrentSession, CurrentUser
from app.db.enums import UserRole

router = APIRouter(prefix="/api/me", tags=["me"])


class MeUser(BaseModel):
    id: uuid.UUID
    display_name: str
    role: UserRole


class MeSession(BaseModel):
    expires_at: datetime


class MeResponse(BaseModel):
    user: MeUser
    session: MeSession


@router.get("")
async def get_me(user: CurrentUser, session: CurrentSession) -> MeResponse:
    return MeResponse(
        user=MeUser(id=user.id, display_name=user.display_name, role=user.role),
        session=MeSession(expires_at=session.expires_at),
    )
