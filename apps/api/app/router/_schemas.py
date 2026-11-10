"""auth・me・admin が共有する応答の形と小さな部品。"""

import re
import uuid
from datetime import datetime

from pydantic import BaseModel

from app.core.errors import ApiError
from app.db.enums import UserRole
from app.db.models import User, UserSession


class GitHubInfo(BaseModel):
    login: str
    avatar_url: str | None


class UserOut(BaseModel):
    id: uuid.UUID
    display_name: str
    email: str | None
    role: UserRole
    # 連携していなければ null
    github: GitHubInfo | None
    has_password: bool
    # 管理者が一時パスワードを発行した直後。画面はパスワードの変更へ送る
    must_change_password: bool
    disabled: bool
    created_at: datetime
    last_login_at: datetime | None


def user_out(user: User) -> UserOut:
    return UserOut(
        id=user.id,
        display_name=user.display_name,
        email=user.email,
        role=user.role,
        github=(
            GitHubInfo(login=user.github_login, avatar_url=user.github_avatar_url)
            if user.github_id is not None and user.github_login
            else None
        ),
        has_password=user.password_hash is not None,
        must_change_password=user.must_change_password,
        disabled=user.disabled_at is not None,
        created_at=user.created_at,
        last_login_at=user.last_login_at,
    )


class SessionInfo(BaseModel):
    id: uuid.UUID
    expires_at: datetime
    remember: bool
    reauth_at: datetime | None


def session_info(session: UserSession) -> SessionInfo:
    return SessionInfo(
        id=session.id,
        expires_at=session.expires_at,
        remember=session.remember,
        reauth_at=session.reauth_at,
    )


def invalid_field(field: str, message: str) -> ApiError:
    """422 invalid（`fields` に 1 つの欄）。pydantic の検証エラーと同じ形。"""
    return ApiError(
        422, "invalid", message, extra={"fields": [{"loc": [field], "message": message}]}
    )


class Ok(BaseModel):
    ok: bool = True


# ---------------------------------------------------------------- User-Agent の要約

_BROWSERS = (
    ("Edge", r"Edg(?:e|A|iOS)?/"),
    ("Opera", r"OPR/"),
    ("Firefox", r"Firefox/|FxiOS/"),
    ("Chrome", r"Chrome/|CriOS/"),
    ("Safari", r"Safari/"),
)
_SYSTEMS = (
    ("iOS", r"iPhone|iPad|iPod"),
    ("Android", r"Android"),
    ("Windows", r"Windows"),
    ("macOS", r"Mac OS X|Macintosh"),
    ("ChromeOS", r"CrOS"),
    ("Linux", r"Linux"),
)


def describe_device(user_agent: str | None) -> str:
    """「Chrome · macOS」の形。分からなければ「不明な端末」。"""
    if not user_agent:
        return "不明な端末"
    browser = next((n for n, p in _BROWSERS if re.search(p, user_agent)), None)
    system = next((n for n, p in _SYSTEMS if re.search(p, user_agent)), None)
    parts = [p for p in (browser, system) if p]
    return " · ".join(parts) if parts else user_agent[:40]
