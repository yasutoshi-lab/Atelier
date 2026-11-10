"""GitHub OAuth の一時 Cookie と、画面（Next.js）へ戻すリダイレクト。

## 一時 Cookie（HttpOnly・SameSite=Lax・署名つき・10 分）

- `atelier_oauth`（Path `/api/auth/github`）: state の nonce・mode（login / reauth / link /
  refresh）・next・remember・招待コード・利用者 id
- `atelier_signup`（Path `/api/auth`）: 初回登録を待つ GitHub の情報（id・login・name・avatar・
  確認済みメール）・許可の理由・招待 id・next・remember

## 画面へ戻す形

`{app_origin}{path}?result=<kind>[&login=<github_login>]`。kind は auth.py の docstring。
`app_origin`（app/config.py）は GITHUB_REDIRECT_URL のオリジン。無ければ ALLOWED_ORIGINS の先頭。
`next` は同一オリジンの相対パス（`/` で始まり `//`・`/\\` で始まらない）だけ受け、それ以外は `/`。
"""

import secrets
from datetime import timedelta
from typing import Any
from urllib.parse import parse_qsl, urlencode, urlsplit, urlunsplit

from fastapi import Request, Response
from fastapi.responses import RedirectResponse
from sqlalchemy.ext.asyncio import AsyncSession

from app.config import Settings
from app.core.errors import ApiError
from app.core.security import get_current_session
from app.core.signing import sign, unsign
from app.db.models import UserSession

OAUTH_COOKIE = "atelier_oauth"
OAUTH_COOKIE_PATH = "/api/auth/github"
SIGNUP_COOKIE = "atelier_signup"
SIGNUP_COOKIE_PATH = "/api/auth"
TEMP_COOKIE_AGE = timedelta(minutes=10)

OAUTH_PURPOSE = "oauth_state"
SIGNUP_PURPOSE = "signup"


def safe_next(value: str | None, default: str = "/") -> str:
    if not value or len(value) > 2048:
        return default
    if not value.startswith("/") or value.startswith("//") or value.startswith("/\\"):
        return default
    if any(ord(c) < 0x20 or c == "\\" for c in value):
        return default
    parts = urlsplit(value)
    if parts.scheme or parts.netloc:
        return default
    return value


def page_url(settings: Settings, path: str, **query: str | None) -> str:
    """画面の絶対 URL。`path` に既にあるクエリには `query` を足す（同じ名前は上書き）。"""
    parts = urlsplit(path)
    items = [(k, v) for k, v in parse_qsl(parts.query, keep_blank_values=True) if k not in query]
    items += [(k, v) for k, v in query.items() if v is not None]
    rel = urlunsplit(("", "", parts.path or "/", urlencode(items), parts.fragment))
    return f"{settings.app_origin}{rel}"


def redirect(url: str) -> RedirectResponse:
    res = RedirectResponse(url, status_code=302)
    res.headers["Cache-Control"] = "no-store"
    return res


def _set_temp_cookie(
    response: Response, settings: Settings, name: str, path: str, value: str
) -> None:
    response.set_cookie(
        name,
        value,
        max_age=int(TEMP_COOKIE_AGE.total_seconds()),
        path=path,
        httponly=True,
        samesite="lax",
        secure=settings.COOKIE_SECURE,
    )


def _delete_cookie(response: Response, settings: Settings, name: str, path: str) -> None:
    response.delete_cookie(
        name, path=path, httponly=True, samesite="lax", secure=settings.COOKIE_SECURE
    )


# ---------------------------------------------------------------- state


def new_oauth_state(
    settings: Settings,
    *,
    mode: str,
    next_path: str | None = None,
    remember: bool = False,
    invite: str | None = None,
    user_id: str | None = None,
) -> tuple[str, str]:
    """(GitHub に渡す state, Cookie の値)。"""
    nonce = secrets.token_urlsafe(24)
    cookie = sign(
        settings,
        OAUTH_PURPOSE,
        {
            "nonce": nonce,
            "mode": mode,
            "next": next_path,
            "remember": remember,
            "invite": invite,
            "uid": user_id,
        },
    )
    return nonce, cookie


def read_oauth_state(request: Request, settings: Settings) -> dict[str, Any] | None:
    data = unsign(
        settings, OAUTH_PURPOSE, request.cookies.get(OAUTH_COOKIE), max_age=TEMP_COOKIE_AGE
    )
    return data if isinstance(data, dict) and isinstance(data.get("nonce"), str) else None


def set_oauth_cookie(response: Response, settings: Settings, value: str) -> None:
    _set_temp_cookie(response, settings, OAUTH_COOKIE, OAUTH_COOKIE_PATH, value)


def clear_oauth_cookie(response: Response, settings: Settings) -> None:
    _delete_cookie(response, settings, OAUTH_COOKIE, OAUTH_COOKIE_PATH)


# ---------------------------------------------------------------- 初回登録


def set_signup_cookie(response: Response, settings: Settings, data: dict[str, Any]) -> None:
    _set_temp_cookie(
        response, settings, SIGNUP_COOKIE, SIGNUP_COOKIE_PATH, sign(settings, SIGNUP_PURPOSE, data)
    )


def read_signup(request: Request, settings: Settings) -> dict[str, Any] | None:
    data = unsign(
        settings, SIGNUP_PURPOSE, request.cookies.get(SIGNUP_COOKIE), max_age=TEMP_COOKIE_AGE
    )
    return data if isinstance(data, dict) and "github_id" in data else None


def clear_signup_cookie(response: Response, settings: Settings) -> None:
    _delete_cookie(response, settings, SIGNUP_COOKIE, SIGNUP_COOKIE_PATH)


# ---------------------------------------------------------------- セッション


async def optional_session(
    request: Request, db: AsyncSession, settings: Settings
) -> UserSession | None:
    """有効なセッションがあれば返す（`request.state.user` も置かれる）。無ければ None。"""
    try:
        return await get_current_session(request, db, settings)
    except ApiError:
        return None


def client_ip(request: Request) -> str | None:
    return request.client.host if request.client else None
