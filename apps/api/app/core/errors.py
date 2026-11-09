"""API のエラーの形（設計 7 節）。

応答はすべて `{"error": {"kind": "...", "message": "..."}}`。`kind` は画面の文言の鍵、
`message` は開発者向けの説明（画面にそのまま出す前提ではない）。

使い方:
    from app.core.errors import ApiError
    raise ApiError(409, "already_exists", "このユーザー名は登録済みです")
    raise ApiError.not_found()            # 404 not_found
    raise ApiError(429, "queue_full", "...", headers={"Retry-After": "10"})

決まった kind:
    401 unauthenticated / 403 forbidden / 404 not_found / 422 invalid（検証エラー。
    `error.fields` に欄ごとの理由を付ける）/ 500 internal / 503 db_unavailable
    それ以外（reauth_required・not_registered・queue_full など）は各 Phase が足す。
"""

import logging
from typing import Any

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from starlette.exceptions import HTTPException as StarletteHTTPException

log = logging.getLogger(__name__)

# HTTPException（ルートが無い 404・405 など）を形に揃えるときの kind
_KIND_BY_STATUS = {
    400: "bad_request",
    401: "unauthenticated",
    403: "forbidden",
    404: "not_found",
    405: "method_not_allowed",
    409: "conflict",
    413: "too_large",
    422: "invalid",
    429: "too_many_requests",
}


class ApiError(Exception):
    def __init__(
        self,
        status: int,
        kind: str,
        message: str = "",
        *,
        headers: dict[str, str] | None = None,
        extra: dict[str, Any] | None = None,
    ) -> None:
        super().__init__(f"{status} {kind}: {message}")
        self.status = status
        self.kind = kind
        self.message = message
        self.headers = headers
        # error の中に足す情報（例: {"fields": [...]}、{"retry_at": "..."}）
        self.extra = extra or {}

    @classmethod
    def unauthenticated(cls, message: str = "ログインしてください") -> "ApiError":
        return cls(401, "unauthenticated", message)

    @classmethod
    def forbidden(cls, message: str = "この操作はできません") -> "ApiError":
        return cls(403, "forbidden", message)

    @classmethod
    def not_found(cls, message: str = "見つかりません") -> "ApiError":
        return cls(404, "not_found", message)


def error_response(
    status: int,
    kind: str,
    message: str,
    *,
    headers: dict[str, str] | None = None,
    extra: dict[str, Any] | None = None,
) -> JSONResponse:
    body = {"error": {"kind": kind, "message": message, **(extra or {})}}
    return JSONResponse(body, status_code=status, headers=headers)


async def _api_error(_: Request, exc: Exception) -> JSONResponse:
    assert isinstance(exc, ApiError)
    return error_response(exc.status, exc.kind, exc.message, headers=exc.headers, extra=exc.extra)


async def _http_error(_: Request, exc: Exception) -> JSONResponse:
    assert isinstance(exc, StarletteHTTPException)
    kind = _KIND_BY_STATUS.get(exc.status_code, "error")
    message = exc.detail if isinstance(exc.detail, str) else kind
    return error_response(exc.status_code, kind, message, headers=exc.headers)


def _loc(loc: tuple[Any, ...] | list[Any]) -> list[Any]:
    # ("body", "email") → ["email"]。どこから来た値かは画面に要らない
    items = list(loc)
    if items and items[0] in ("body", "query", "path", "header", "cookie"):
        items = items[1:]
    return items


async def _validation_error(_: Request, exc: Exception) -> JSONResponse:
    assert isinstance(exc, RequestValidationError)
    fields = [{"loc": _loc(e.get("loc", ())), "message": e.get("msg", "")} for e in exc.errors()]
    message = "; ".join(
        f"{'.'.join(str(p) for p in f['loc']) or '(body)'}: {f['message']}" for f in fields
    )
    message = message or "入力が正しくありません"
    return error_response(422, "invalid", message, extra={"fields": fields})


async def _unhandled(_: Request, exc: Exception) -> JSONResponse:
    log.exception("unhandled error", exc_info=exc)
    return error_response(500, "internal", "サーバーでエラーが起きました")


def install_error_handlers(app: FastAPI) -> None:
    app.add_exception_handler(ApiError, _api_error)
    app.add_exception_handler(StarletteHTTPException, _http_error)
    app.add_exception_handler(RequestValidationError, _validation_error)
    app.add_exception_handler(Exception, _unhandled)
