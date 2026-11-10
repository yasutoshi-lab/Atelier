"""CSRF の対策: 状態を変える要求の Origin を確かめる（設計 5.4 節の最後の行）。

POST / PUT / PATCH / DELETE は、`Origin`（無ければ `Referer` のオリジン）が ALLOWED_ORIGINS の
どれかと一致しなければ 403 `origin_not_allowed` で断る。

- **どちらのヘッダも無い要求も断る。** ブラウザは fetch の POST に必ず Origin を付けるので、
  無いのは curl やスクリプトだけ。curl では `-H 'Origin: http://localhost:3000'` を付ける。
  テストの `client` フィクスチャは既定で Origin を付ける
- `Origin: null`（サンドボックスの iframe など）も断る
- GET / HEAD / OPTIONS は見ない（状態を変えない口にする）

ASGI のミドルウェアとして書く（BaseHTTPMiddleware は SSE の応答と相性が悪いため）。
"""

from collections.abc import Iterable
from urllib.parse import urlsplit

from starlette.datastructures import Headers
from starlette.types import ASGIApp, Receive, Scope, Send

from app.core.errors import error_response

UNSAFE_METHODS = frozenset({"POST", "PUT", "PATCH", "DELETE"})


def _normalize(origin: str) -> str:
    return origin.strip().rstrip("/").lower()


def referer_origin(referer: str | None) -> str | None:
    if not referer:
        return None
    parts = urlsplit(referer)
    if not parts.scheme or not parts.netloc:
        return None
    return f"{parts.scheme}://{parts.netloc}"


class OriginCheckMiddleware:
    def __init__(self, app: ASGIApp, allowed_origins: Iterable[str]) -> None:
        self.app = app
        self.allowed = frozenset(_normalize(o) for o in allowed_origins)

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] != "http" or scope["method"] not in UNSAFE_METHODS:
            await self.app(scope, receive, send)
            return
        headers = Headers(scope=scope)
        origin = headers.get("origin") or referer_origin(headers.get("referer"))
        if origin is None or _normalize(origin) not in self.allowed:
            response = error_response(
                403,
                "origin_not_allowed",
                "この要求の Origin は許可されていません（ALLOWED_ORIGINS）",
            )
            await response(scope, receive, send)
            return
        await self.app(scope, receive, send)
