"""SESSION_SECRET による署名（HMAC-SHA256）。

一時 Cookie（OAuth の state・初回登録）と招待コードに使う。

形: `<base64url(JSON)>.<発行時刻（秒）>.<base64url(HMAC)>`。HMAC の鍵は SESSION_SECRET、
`purpose`（"oauth_state" など）を混ぜて、用途の違う値を取り違えて通さないようにする。
中身は署名するだけで暗号化しない（ブラウザに見えてよいものだけ入れる）。

    token = sign(settings, "oauth_state", {"nonce": "..."})
    data = unsign(settings, "oauth_state", token, max_age=timedelta(minutes=10))  # 不正なら None

SESSION_SECRET が無ければ 503 `secret_unavailable`（config.py の「使う口で断る」）。
"""

import base64
import hashlib
import hmac
import json
import time
from datetime import timedelta
from typing import Any

from app.config import Settings
from app.core.errors import ApiError


def _b64(data: bytes) -> str:
    return base64.urlsafe_b64encode(data).rstrip(b"=").decode()


def _unb64(text: str) -> bytes:
    return base64.urlsafe_b64decode(text + "=" * (-len(text) % 4))


def secret_key(settings: Settings) -> bytes:
    if not settings.SESSION_SECRET:
        raise ApiError(503, "secret_unavailable", "SESSION_SECRET が設定されていません")
    return settings.SESSION_SECRET.encode()


def mac(settings: Settings, purpose: str, message: str) -> bytes:
    """`purpose` ごとに分けた HMAC-SHA256。"""
    return hmac.new(
        secret_key(settings), f"{purpose}\x00{message}".encode(), hashlib.sha256
    ).digest()


def sign(settings: Settings, purpose: str, data: Any, *, now: float | None = None) -> str:
    payload = _b64(json.dumps(data, separators=(",", ":"), ensure_ascii=False).encode())
    issued = str(int(time.time() if now is None else now))
    body = f"{payload}.{issued}"
    return f"{body}.{_b64(mac(settings, purpose, body))}"


def unsign(
    settings: Settings,
    purpose: str,
    token: str | None,
    *,
    max_age: timedelta,
    now: float | None = None,
) -> Any | None:
    """署名と期限を確かめて中身を返す。改ざん・期限切れ・形の誤りは None。"""
    if not token:
        return None
    secret_key(settings)  # 鍵が無いときは None ではなく 503
    try:
        payload, issued, signature = token.split(".")
        expected = mac(settings, purpose, f"{payload}.{issued}")
        if not hmac.compare_digest(_unb64(signature), expected):
            return None
        age = (time.time() if now is None else now) - int(issued)
        if age < 0 or age > max_age.total_seconds():
            return None
        return json.loads(_unb64(payload))
    except (ValueError, json.JSONDecodeError):
        return None
