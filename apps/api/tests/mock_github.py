"""モックの GitHub（OAuth と API）。pytest のトランスポートとしても、単独のサーバーとしても動く。

## 単独のサーバー（Playwright の e2e など）

apps/api で:

    uv run python -m tests.mock_github --port 8211
    MOCK_GITHUB_USER=alice uv run python -m tests.mock_github --port 8211

Backend はこれに向ける:

    GITHUB_OAUTH_URL=http://127.0.0.1:8211 GITHUB_API_URL=http://127.0.0.1:8211 \\
    GITHUB_CLIENT_ID=mock-client GITHUB_CLIENT_SECRET=mock-secret ...

環境変数（起動時の既定。あとから `POST /_mock/config` で変えられる）:

- `MOCK_GITHUB_USER`（既定 `octocat`）: 認可の画面でログインしたことにするユーザー名
- `MOCK_GITHUB_DENY`（既定 空）: `1` なら認可の画面で「キャンセル」したことにする
  （`error=access_denied` で戻す）
- `MOCK_GITHUB_ORG_MEMBERS`（既定 空）: Organization のメンバーにするユーザー名（カンマ区切り。
  どの org でも所属扱い）

ブラウザごとに変えたいときは、モックのオリジンに Cookie `mock_github_user=<名前>`・
`mock_github_deny=1` を置く（Playwright の `context.addCookies`）。Cookie が設定より優先する。

## 口

- `GET /login/oauth/authorize?client_id&redirect_uri&state&scope`: 画面を出さずに
  `redirect_uri?code=...&state=...` へ 302（キャンセルなら `?error=access_denied&state=...`）
- `POST /login/oauth/access_token`（form か JSON。`code`）:
  `{"access_token", "token_type", "scope"}`。
  知らないコード・使用済みのコードは 200 で `{"error": "bad_verification_code"}`（GitHub と同じ）
- `GET /user`・`GET /user/emails`（`Authorization: Bearer <token>`）
- `GET /orgs/{org}/members/{user}`: メンバーなら 204、それ以外は 404
- `GET /_mock/config`・`POST /_mock/config`（`{"user", "deny", "org_members", "fail"}`。
  `fail` は `{"/user": 502}` の形で、そのパスにその状態コードを返す）・
  `POST /_mock/reset`・`GET /_mock/requests`（受けた要求の一覧）

ユーザーの値は決まった形で作る: id は名前から決まる数、name は `<User> Mock`、メールは
`<user>@example.com`（主・確認済み）と `<user>@users.noreply.github.com`（確認済み）と
`<user>.unverified@example.com`（未確認）。`profiles[login]` で個別に上書きできる。

## pytest

    mock = MockGitHub(user="octocat")
    app.state.github_transport = mock.transport()   # Backend からの呼び出しがここへ来る
    mock.unreachable = True                         # httpx.ConnectError を出す（届かない）

tests/auth/conftest.py の `github` フィクスチャがこれを組み込む。
"""

import argparse
import hashlib
import os
import secrets
from dataclasses import dataclass, field
from typing import Any
from urllib.parse import urlencode, urlsplit, urlunsplit

import httpx
from fastapi import FastAPI, Request, Response
from fastapi.responses import JSONResponse, RedirectResponse


def _flag(value: str | None) -> bool:
    return (value or "").strip().lower() in ("1", "true", "yes", "on")


def _with_query(url: str, params: dict[str, str]) -> str:
    parts = urlsplit(url)
    query = "&".join(q for q in (parts.query, urlencode(params)) if q)
    return urlunsplit((parts.scheme, parts.netloc, parts.path, query, parts.fragment))


def default_profile(login: str) -> dict[str, Any]:
    key = login.lower()
    return {
        "id": int(hashlib.sha256(key.encode()).hexdigest()[:8], 16) % 1_000_000_000 + 1,
        "login": login,
        "name": f"{login.capitalize()} Mock",
        "avatar_url": f"https://avatars.example.com/u/{key}.png",
        "emails": [
            {"email": f"{key}@example.com", "primary": True, "verified": True},
            {"email": f"{key}@users.noreply.github.com", "primary": False, "verified": True},
            {"email": f"{key}.unverified@example.com", "primary": False, "verified": False},
        ],
    }


@dataclass
class MockGitHub:
    user: str = "octocat"
    deny: bool = False
    org_members: set[str] = field(default_factory=set)
    # pytest だけ: true で、トランスポートが httpx.ConnectError を出す
    unreachable: bool = False
    # パス → 状態コード。そのパスへの要求にその状態コードを返す（{"/user": 502} など）
    fail: dict[str, int] = field(default_factory=dict)
    # ユーザー名（小文字）→ default_profile を上書きする値
    profiles: dict[str, dict[str, Any]] = field(default_factory=dict)
    codes: dict[str, str] = field(default_factory=dict)
    tokens: dict[str, str] = field(default_factory=dict)
    requests: list[str] = field(default_factory=list)

    @classmethod
    def from_env(cls) -> "MockGitHub":
        members = os.environ.get("MOCK_GITHUB_ORG_MEMBERS", "")
        return cls(
            user=os.environ.get("MOCK_GITHUB_USER") or "octocat",
            deny=_flag(os.environ.get("MOCK_GITHUB_DENY")),
            org_members={m.strip().lower() for m in members.split(",") if m.strip()},
        )

    def profile(self, login: str) -> dict[str, Any]:
        return {**default_profile(login), **self.profiles.get(login.lower(), {})}

    def reset(self) -> None:
        self.codes.clear()
        self.tokens.clear()
        self.requests.clear()

    # ------------------------------------------------------------ ASGI アプリ

    @property
    def app(self) -> FastAPI:
        if not hasattr(self, "_app"):
            self._app = self._build_app()
        return self._app

    def _token_user(self, request: Request) -> str | None:
        auth = request.headers.get("authorization", "")
        scheme, _, token = auth.partition(" ")
        if scheme.lower() not in ("bearer", "token"):
            return None
        return self.tokens.get(token.strip())

    def _build_app(self) -> FastAPI:
        app = FastAPI(title="mock github", openapi_url=None, docs_url=None, redoc_url=None)
        unauthorized = {"message": "Bad credentials"}

        @app.middleware("http")
        async def record(request: Request, call_next: Any) -> Response:
            self.requests.append(f"{request.method} {request.url.path}")
            status = self.fail.get(request.url.path)
            if status is not None:
                return JSONResponse({"message": "mock failure"}, status_code=status)
            return await call_next(request)

        @app.get("/login/oauth/authorize")
        async def authorize(request: Request, redirect_uri: str, state: str = "") -> Response:
            user = request.cookies.get("mock_github_user") or self.user
            deny = _flag(request.cookies.get("mock_github_deny")) or self.deny
            if deny:
                params = {
                    "error": "access_denied",
                    "error_description": "The user has denied your application access.",
                    "state": state,
                }
                return RedirectResponse(_with_query(redirect_uri, params), status_code=302)
            code = secrets.token_urlsafe(16)
            self.codes[code] = user
            return RedirectResponse(
                _with_query(redirect_uri, {"code": code, "state": state}), status_code=302
            )

        @app.post("/login/oauth/access_token")
        async def access_token(request: Request) -> Response:
            if request.headers.get("content-type", "").startswith("application/json"):
                body = await request.json()
            else:
                body = dict(await request.form())
            user = self.codes.pop(str(body.get("code", "")), None)
            if user is None:
                return JSONResponse(
                    {
                        "error": "bad_verification_code",
                        "error_description": "The code passed is incorrect or expired.",
                    }
                )
            token = f"gho_{secrets.token_urlsafe(24)}"
            self.tokens[token] = user
            return JSONResponse(
                {"access_token": token, "token_type": "bearer", "scope": "read:user,user:email"}
            )

        @app.get("/user")
        async def get_user(request: Request) -> Response:
            login = self._token_user(request)
            if login is None:
                return JSONResponse(unauthorized, status_code=401)
            p = self.profile(login)
            return JSONResponse(
                {
                    "id": p["id"],
                    "login": p["login"],
                    "name": p["name"],
                    "avatar_url": p["avatar_url"],
                    "type": "User",
                }
            )

        @app.get("/user/emails")
        async def get_emails(request: Request) -> Response:
            login = self._token_user(request)
            if login is None:
                return JSONResponse(unauthorized, status_code=401)
            emails = [{**e, "visibility": None} for e in self.profile(login)["emails"]]
            return JSONResponse(emails)

        @app.get("/orgs/{org}/members/{user}")
        async def org_member(request: Request, org: str, user: str) -> Response:
            if self._token_user(request) is None:
                return JSONResponse(unauthorized, status_code=401)
            if user.lower() in self.org_members:
                return Response(status_code=204)
            return JSONResponse({"message": "Not Found"}, status_code=404)

        @app.get("/_mock/config")
        async def get_config() -> dict[str, Any]:
            return {
                "user": self.user,
                "deny": self.deny,
                "org_members": sorted(self.org_members),
                "fail": self.fail,
            }

        @app.post("/_mock/config")
        async def set_config(request: Request) -> dict[str, Any]:
            body = await request.json()
            if "user" in body:
                self.user = str(body["user"])
            if "deny" in body:
                self.deny = bool(body["deny"])
            if "fail" in body:
                self.fail = {str(k): int(v) for k, v in dict(body["fail"]).items()}
            if "org_members" in body:
                self.org_members = {str(m).lower() for m in body["org_members"]}
            return await get_config()

        @app.post("/_mock/reset")
        async def reset() -> dict[str, bool]:
            self.reset()
            return {"ok": True}

        @app.get("/_mock/requests")
        async def get_requests() -> list[str]:
            return self.requests

        return app

    # ------------------------------------------------------------ pytest

    def transport(self) -> httpx.AsyncBaseTransport:
        return _Transport(self)


class _Transport(httpx.AsyncBaseTransport):
    def __init__(self, mock: MockGitHub) -> None:
        self.mock = mock
        self.inner = httpx.ASGITransport(app=mock.app)

    async def handle_async_request(self, request: httpx.Request) -> httpx.Response:
        if self.mock.unreachable:
            raise httpx.ConnectError("mock: github.com に届かない", request=request)
        return await self.inner.handle_async_request(request)


def main() -> None:
    import uvicorn

    parser = argparse.ArgumentParser(description="モックの GitHub（OAuth と API）")
    parser.add_argument("--host", default="127.0.0.1")
    parser.add_argument("--port", type=int, default=8201)
    args = parser.parse_args()
    mock = MockGitHub.from_env()
    uvicorn.run(mock.app, host=args.host, port=args.port, log_level="info")


if __name__ == "__main__":
    main()
