"""GitHub OAuth（認可コードフロー）と API の呼び出し（設計 5.4 節）。

- 認可の画面: `{GITHUB_OAUTH_URL}/login/oauth/authorize`、トークン: `.../login/oauth/access_token`
- API: `{GITHUB_API_URL}/user`・`/user/emails`・`/orgs/{org}/members/{user}`
- アクセストークンはログインの処理の間だけ使い、保存しない
- e2e では GITHUB_OAUTH_URL・GITHUB_API_URL をモック（tests/mock_github.py）に向ける。
  pytest では `app.state.github_transport` に httpx のトランスポートを置くと、それで呼ぶ

失敗の分け方（画面の表示が変わる）:
- `GitHubUnavailable`: 届かない・時間切れ・5xx・応答の形が違う → `github_unreachable`
- `GitHubBadCode`: コードが無効（使用済み・期限切れ）→ `state_invalid`（やり直してもらう）
"""

from dataclasses import dataclass, field
from typing import Any
from urllib.parse import quote, urlencode

import httpx
from fastapi import Request

from app.config import Settings, get_app_settings

TIMEOUT = httpx.Timeout(10.0, connect=5.0)
BASE_SCOPES = ("read:user", "user:email")


class GitHubError(Exception):
    pass


class GitHubUnavailable(GitHubError):
    pass


class GitHubBadCode(GitHubError):
    pass


@dataclass
class GitHubIdentity:
    id: int
    login: str
    name: str | None
    avatar_url: str | None
    # 確認済みのメール（主のものを先頭に）。小文字
    emails: list[str] = field(default_factory=list)


def scopes(org: str) -> str:
    return " ".join((*BASE_SCOPES, "read:org") if org else BASE_SCOPES)


class GitHubClient:
    def __init__(self, settings: Settings, transport: httpx.AsyncBaseTransport | None = None):
        self.settings = settings
        self.transport = transport

    @property
    def configured(self) -> bool:
        return bool(self.settings.GITHUB_CLIENT_ID and self.settings.GITHUB_CLIENT_SECRET)

    def authorize_url(self, state: str, *, org: str = "") -> str:
        query = urlencode(
            {
                "client_id": self.settings.GITHUB_CLIENT_ID or "",
                "redirect_uri": self.settings.github_redirect_url,
                "scope": scopes(org),
                "state": state,
                "allow_signup": "true",
            }
        )
        return f"{self.settings.GITHUB_OAUTH_URL}/login/oauth/authorize?{query}"

    def _client(self) -> httpx.AsyncClient:
        return httpx.AsyncClient(
            transport=self.transport,
            timeout=TIMEOUT,
            headers={"User-Agent": "atelier-with-qwen", "Accept": "application/json"},
        )

    async def _request(self, method: str, url: str, **kwargs: Any) -> httpx.Response:
        try:
            async with self._client() as client:
                res = await client.request(method, url, **kwargs)
        except httpx.HTTPError as e:
            raise GitHubUnavailable(f"{type(e).__name__}: {url}") from e
        if res.status_code >= 500:
            raise GitHubUnavailable(f"{res.status_code}: {url}")
        return res

    async def exchange_code(self, code: str) -> str:
        res = await self._request(
            "POST",
            f"{self.settings.GITHUB_OAUTH_URL}/login/oauth/access_token",
            data={
                "client_id": self.settings.GITHUB_CLIENT_ID or "",
                "client_secret": self.settings.GITHUB_CLIENT_SECRET or "",
                "code": code,
                "redirect_uri": self.settings.github_redirect_url,
            },
        )
        try:
            body = res.json()
        except ValueError as e:
            raise GitHubUnavailable("access_token の応答が JSON ではありません") from e
        # GitHub はコードが無効でも 200 で {"error": "bad_verification_code"} を返す
        token = body.get("access_token") if isinstance(body, dict) else None
        if res.status_code == 200 and token:
            return str(token)
        if isinstance(body, dict) and body.get("error"):
            raise GitHubBadCode(str(body["error"]))
        raise GitHubUnavailable(f"access_token: {res.status_code}")

    def _auth(self, token: str) -> dict[str, str]:
        return {"Authorization": f"Bearer {token}", "Accept": "application/vnd.github+json"}

    async def _get_json(self, token: str, path: str) -> Any:
        res = await self._request(
            "GET", f"{self.settings.GITHUB_API_URL}{path}", headers=self._auth(token)
        )
        if res.status_code != 200:
            raise GitHubUnavailable(f"{path}: {res.status_code}")
        try:
            return res.json()
        except ValueError as e:
            raise GitHubUnavailable(f"{path} の応答が JSON ではありません") from e

    async def get_user(self, token: str) -> dict[str, Any]:
        body = await self._get_json(token, "/user")
        if not isinstance(body, dict) or "id" not in body or "login" not in body:
            raise GitHubUnavailable("/user の形が違います")
        return body

    async def get_verified_emails(self, token: str) -> list[str]:
        body = await self._get_json(token, "/user/emails")
        if not isinstance(body, list):
            raise GitHubUnavailable("/user/emails の形が違います")
        items = [e for e in body if isinstance(e, dict) and e.get("verified") and e.get("email")]
        items.sort(key=lambda e: not e.get("primary"))
        emails: list[str] = []
        for e in items:
            email = str(e["email"]).lower()
            if email not in emails and not email.endswith("@users.noreply.github.com"):
                emails.append(email)
        return emails

    async def is_org_member(self, token: str, org: str, login: str) -> bool:
        """204 なら所属。404・302（要求した人が所属していない）などは所属していない扱い。"""
        res = await self._request(
            "GET",
            f"{self.settings.GITHUB_API_URL}/orgs/{quote(org, safe='')}/members/"
            f"{quote(login, safe='')}",
            headers=self._auth(token),
        )
        return res.status_code == 204

    async def fetch_identity(self, token: str) -> GitHubIdentity:
        user = await self.get_user(token)
        emails = await self.get_verified_emails(token)
        return GitHubIdentity(
            id=int(user["id"]),
            login=str(user["login"]),
            name=(str(user["name"]).strip() or None) if user.get("name") else None,
            avatar_url=str(user["avatar_url"]) if user.get("avatar_url") else None,
            emails=emails,
        )


def get_github(request: Request) -> GitHubClient:
    """ルートの依存。テストは `app.state.github_transport` でトランスポートを差し替える。"""
    return GitHubClient(
        get_app_settings(request), getattr(request.app.state, "github_transport", None)
    )
