"""LAN の IP で開くとき（GITHUB_REDIRECT_URL を LAN のオリジンにしたとき）の戻り先。

ログイン途中の一時 Cookie は GitHub から戻る先のオリジンに置かれるので、そのあとの画面も
同じオリジンへ戻す。ALLOWED_ORIGINS の先頭（localhost）へ戻すと、続きの登録ができない。
"""

from urllib.parse import parse_qsl, urlsplit

import pytest

from app.config import Settings
from app.db.enums import UserRole
from tests.auth.test_github import allow
from tests.conftest import ORIGIN

LAN = "http://192.168.11.14:3000"


@pytest.fixture
def settings(settings: Settings) -> Settings:
    return settings.model_copy(
        update={
            "ALLOWED_ORIGINS": [ORIGIN, LAN],
            "GITHUB_REDIRECT_URL": f"{LAN}/api/auth/github/callback",
        }
    )


async def test_callback_returns_to_lan_origin(client, db, github, github_login) -> None:
    await allow(db, "octocat")
    start = await client.get("/api/auth/github/start")
    query = dict(parse_qsl(urlsplit(start.headers["location"]).query))
    assert query["redirect_uri"] == f"{LAN}/api/auth/github/callback"

    res = await github_login(client, github, user="octocat")
    assert res.status_code == 302
    url = urlsplit(res.headers["location"])
    assert (f"{url.scheme}://{url.netloc}", url.path) == (LAN, "/signup")


async def test_invite_url_uses_lan_origin(client, make_user, login_as) -> None:
    await login_as(await make_user(role=UserRole.ADMIN))
    invite = (await client.post("/api/admin/invites", json={})).json()
    assert invite["url"] == f"{LAN}/invite/{invite['code']}"
