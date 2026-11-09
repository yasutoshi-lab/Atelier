"""認証のテストの土台（tests/conftest.py に足す分）。

- `settings`: GitHub の OAuth App（ダミー）・モックの URL・ADMIN_GITHUB_LOGIN=`boss` を足す
- `github`: tests/mock_github.py の MockGitHub。`app.state.github_transport` に組み込む
- `github_login(client, github, **start_params)`: start → モックの認可 → callback を通し、
  callback の応答（画面へ戻す 302）を返す
- `gh_user(login, **fields)`: make_user で GitHub の利用者を作り、モックのそのユーザーの id を
  合わせる
- `landing(res)`: 302 の行き先を (パス, クエリの dict) にする
"""

from collections.abc import Awaitable, Callable
from urllib.parse import parse_qsl, urlsplit

import httpx
import pytest
from fastapi import FastAPI

from app.config import Settings
from tests.conftest import ORIGIN
from tests.mock_github import MockGitHub

ADMIN_LOGIN = "boss"


@pytest.fixture
def settings(settings: Settings) -> Settings:
    return settings.model_copy(
        update={
            "GITHUB_CLIENT_ID": "mock-client",
            "GITHUB_CLIENT_SECRET": "mock-secret",
            "GITHUB_OAUTH_URL": "https://github.mock",
            "GITHUB_API_URL": "https://api.github.mock",
            "ADMIN_GITHUB_LOGIN": ADMIN_LOGIN,
        }
    )


@pytest.fixture
def github(app: FastAPI) -> MockGitHub:
    mock = MockGitHub()
    app.state.github_transport = mock.transport()
    return mock


def landing(res: httpx.Response) -> tuple[str, dict[str, str]]:
    assert res.status_code == 302, res.text
    url = urlsplit(res.headers["location"])
    assert f"{url.scheme}://{url.netloc}" == ORIGIN
    return url.path, dict(parse_qsl(url.query))


GitHubLogin = Callable[..., Awaitable[httpx.Response]]


@pytest.fixture
def github_login() -> GitHubLogin:
    async def _login(
        client: httpx.AsyncClient,
        mock: MockGitHub,
        *,
        user: str | None = None,
        **params: object,
    ) -> httpx.Response:
        if user is not None:
            mock.user = user
        start = await client.get("/api/auth/github/start", params=params)
        assert start.status_code == 302, start.text
        async with httpx.AsyncClient(transport=mock.transport()) as gh:
            back = await gh.get(start.headers["location"])
        assert back.status_code == 302
        url = urlsplit(back.headers["location"])
        assert url.path == "/api/auth/github/callback"
        return await client.get(f"{url.path}?{url.query}")

    return _login


@pytest.fixture
def gh_user(make_user, github: MockGitHub):
    async def _make(login: str, **fields: object):
        user = await make_user(github_login=login, **fields)
        github.profiles.setdefault(login.lower(), {})["id"] = user.github_id
        return user

    return _make
