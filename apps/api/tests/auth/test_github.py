"""GitHub のログイン: 5 つの結果の表示・初回登録・許可一覧・招待・Organization・ADMIN_GITHUB_LOGIN・
ログイン中の再確認・連携・取り直し。"""

import time
from datetime import UTC, datetime, timedelta
from urllib.parse import parse_qsl, urlsplit

import httpx
from sqlalchemy import select, update

from app.core.security import SESSION_COOKIE
from app.core.signing import sign
from app.db.enums import UserRole
from app.db.models import AllowlistEntry, Invite, ServerSetting, User, UserSession
from app.router._oauth import OAUTH_COOKIE, OAUTH_PURPOSE, SIGNUP_COOKIE
from tests.auth.conftest import ADMIN_LOGIN, landing
from tests.mock_github import default_profile

AGREE = {"agree_license": True, "agree_responsibility": True}


async def allow(db, *logins: str) -> None:
    for login in logins:
        db.add(AllowlistEntry(github_login=login))
    await db.commit()


# ---------------------------------------------------------------- start


async def test_start_redirects_to_github_with_state_cookie(client, github) -> None:
    res = await client.get("/api/auth/github/start", params={"next": "/library"})
    assert res.status_code == 302
    url = urlsplit(res.headers["location"])
    assert f"{url.scheme}://{url.netloc}{url.path}" == "https://github.mock/login/oauth/authorize"
    query = dict(parse_qsl(url.query))
    assert query["client_id"] == "mock-client"
    assert query["redirect_uri"] == "http://localhost:3000/api/auth/github/callback"
    assert query["scope"] == "read:user user:email"
    assert query["state"]
    cookie = res.headers["set-cookie"]
    assert cookie.startswith(f"{OAUTH_COOKIE}=")
    assert "HttpOnly" in cookie and "Path=/api/auth/github" in cookie
    assert "samesite=lax" in cookie.lower() and "Max-Age=600" in cookie


async def test_start_without_oauth_app(client, app, github) -> None:
    app.state.settings = app.state.settings.model_copy(update={"GITHUB_CLIENT_ID": None})
    assert landing(await client.get("/api/auth/github/start")) == (
        "/login",
        {"result": "github_not_configured"},
    )


async def test_scope_includes_read_org_when_org_is_set(client, db, github) -> None:
    db.add(ServerSetting(key="github_org", value="acme"))
    await db.commit()
    res = await client.get("/api/auth/github/start")
    query = dict(parse_qsl(urlsplit(res.headers["location"]).query))
    assert query["scope"] == "read:user user:email read:org"


# ---------------------------------------------------------------- 5 つの結果


async def test_not_registered_shows_login(client, github, github_login) -> None:
    res = await github_login(client, github, user="octocat")
    assert landing(res) == ("/login", {"result": "not_registered", "login": "octocat"})
    assert SESSION_COOKIE not in client.cookies


async def test_disabled_user(gh_user, client, db, github, github_login, make_user) -> None:
    await allow(db, "octocat")
    await gh_user("octocat", disabled=True)
    res = await github_login(client, github, user="octocat")
    assert landing(res) == ("/login", {"result": "disabled"})
    assert SESSION_COOKIE not in client.cookies


async def test_cancelled(client, db, github, github_login) -> None:
    await allow(db, "octocat")
    github.deny = True
    res = await github_login(client, github)
    assert landing(res) == ("/login", {"result": "cancelled"})
    # state の Cookie は消す
    assert OAUTH_COOKIE not in client.cookies


async def test_state_mismatch(client, db, github) -> None:
    await allow(db, "octocat")
    await client.get("/api/auth/github/start")
    res = await client.get("/api/auth/github/callback", params={"code": "x", "state": "forged"})
    assert landing(res) == ("/login", {"result": "state_invalid"})


async def test_state_without_cookie(client, make_client, github) -> None:
    start = await client.get("/api/auth/github/start")
    state = dict(parse_qsl(urlsplit(start.headers["location"]).query))["state"]
    other = make_client()  # Cookie を持たないブラウザ
    res = await other.get("/api/auth/github/callback", params={"code": "x", "state": state})
    assert landing(res) == ("/login", {"result": "state_invalid"})


async def test_state_expired(client, settings, github) -> None:
    old = time.time() - 11 * 60
    cookie = sign(settings, OAUTH_PURPOSE, {"nonce": "n", "mode": "login"}, now=old)
    client.cookies.set(OAUTH_COOKIE, cookie)
    res = await client.get("/api/auth/github/callback", params={"code": "x", "state": "n"})
    assert landing(res) == ("/login", {"result": "state_invalid"})


async def test_state_tampered(client, settings, github) -> None:
    cookie = sign(settings, OAUTH_PURPOSE, {"nonce": "n", "mode": "login"})
    payload, issued, mac = cookie.split(".")
    client.cookies.set(OAUTH_COOKIE, f"{payload}x.{issued}.{mac}")
    res = await client.get("/api/auth/github/callback", params={"code": "x", "state": "n"})
    assert landing(res) == ("/login", {"result": "state_invalid"})


async def test_bad_code_is_state_invalid(client, github) -> None:
    start = await client.get("/api/auth/github/start")
    state = dict(parse_qsl(urlsplit(start.headers["location"]).query))["state"]
    res = await client.get("/api/auth/github/callback", params={"code": "unknown", "state": state})
    assert landing(res) == ("/login", {"result": "state_invalid"})


async def test_github_unreachable(client, db, github, github_login) -> None:
    await allow(db, "octocat")
    start = await client.get("/api/auth/github/start")
    async with httpx.AsyncClient(transport=github.transport()) as gh:
        back = await gh.get(start.headers["location"])
    github.unreachable = True  # 認可のあと、token の交換で届かない
    url = urlsplit(back.headers["location"])
    res = await client.get(f"{url.path}?{url.query}")
    assert landing(res) == ("/login", {"result": "github_unreachable"})


async def test_github_5xx_is_unreachable(client, db, github, github_login) -> None:
    await allow(db, "octocat")
    github.fail = {"/user": 502}
    res = await github_login(client, github)
    assert landing(res) == ("/login", {"result": "github_unreachable"})


# ---------------------------------------------------------------- 初回登録


async def test_signup_flow(client, db, github, github_login) -> None:
    await allow(db, "octocat")
    res = await github_login(client, github, user="octocat", next="/library?x=1", remember="1")
    assert landing(res) == ("/signup", {})
    assert SIGNUP_COOKIE in client.cookies
    assert SESSION_COOKIE not in client.cookies

    info = (await client.get("/api/auth/signup")).json()
    assert info == {
        "github": {
            "login": "octocat",
            "name": "Octocat Mock",
            "avatar_url": "https://avatars.example.com/u/octocat.png",
        },
        # noreply と未確認は出さない
        "emails": ["octocat@example.com"],
        "display_name": "Octocat Mock",
        "access": "allowlist",
    }

    res = await client.post(
        "/api/auth/signup",
        json={"display_name": " オクト ", "email": "octocat@example.com", **AGREE},
    )
    assert res.status_code == 201, res.text
    body = res.json()
    assert body["next"] == "/library?x=1"
    assert body["user"]["display_name"] == "オクト"
    assert body["user"]["role"] == "user"
    assert body["user"]["github"]["login"] == "octocat"
    assert body["session"]["remember"] is True
    expires = datetime.fromisoformat(body["session"]["expires_at"])
    assert expires - datetime.now(UTC) > timedelta(days=29)
    assert SESSION_COOKIE in client.cookies
    assert SIGNUP_COOKIE not in client.cookies

    user = await db.scalar(select(User).where(User.github_login == "octocat"))
    assert user is not None
    assert user.github_id == default_profile("octocat")["id"]
    assert user.email == "octocat@example.com"
    assert user.agreed_license_at and user.agreed_responsibility_at

    me = await client.get("/api/me")
    assert me.status_code == 200
    assert me.json()["user"]["id"] == str(user.id)


async def test_signup_requires_both_agreements(client, db, github, github_login) -> None:
    await allow(db, "octocat")
    await github_login(client, github)
    res = await client.post(
        "/api/auth/signup",
        json={"display_name": "x", "agree_license": True, "agree_responsibility": False},
    )
    assert res.status_code == 422
    assert res.json()["error"]["fields"] == [
        {"loc": ["agree_responsibility"], "message": "同意が必要です"}
    ]


async def test_signup_email_must_be_verified(client, db, github, github_login) -> None:
    await allow(db, "octocat")
    await github_login(client, github)
    for email in ("octocat.unverified@example.com", "someone@example.com"):
        res = await client.post(
            "/api/auth/signup", json={"display_name": "x", "email": email, **AGREE}
        )
        assert res.status_code == 422
        assert res.json()["error"]["fields"][0]["loc"] == ["email"]
    # メールなしでも登録できる
    res = await client.post("/api/auth/signup", json={"display_name": "x", **AGREE})
    assert res.status_code == 201


async def test_signup_without_cookie(client) -> None:
    res = await client.post("/api/auth/signup", json={"display_name": "x", **AGREE})
    assert res.status_code == 401
    assert res.json()["error"]["kind"] == "signup_expired"
    assert (await client.get("/api/auth/signup")).json()["error"]["kind"] == "signup_expired"


async def test_signup_twice_is_conflict(client, make_client, db, github, github_login) -> None:
    await allow(db, "octocat")
    other = make_client()
    await github_login(client, github)
    await github_login(other, github)
    assert (await client.post("/api/auth/signup", json={"display_name": "a", **AGREE})).is_success
    res = await other.post("/api/auth/signup", json={"display_name": "b", **AGREE})
    assert res.status_code == 409
    assert res.json()["error"]["kind"] == "already_registered"


# ---------------------------------------------------------------- 登録済みのログイン


async def test_existing_user_logs_in_to_next(
    gh_user, client, db, github, github_login, make_user
) -> None:
    await allow(db, "octocat")
    user = await gh_user("octocat")
    res = await github_login(client, github, next="/jobs")
    assert landing(res) == ("/jobs", {})
    assert SESSION_COOKIE in client.cookies
    session = await db.scalar(select(UserSession).where(UserSession.user_id == user.id))
    assert session is not None and session.remember is False


async def test_next_must_be_relative(gh_user, client, db, github, github_login, make_user) -> None:
    await allow(db, "octocat")
    await gh_user("octocat")
    for bad in ("//evil.example/x", "https://evil.example/", "/\\evil.example", "jobs"):
        c_res = await github_login(client, github, next=bad)
        assert landing(c_res) == ("/", {}), bad


async def test_removed_from_allowlist_cannot_log_in(
    gh_user, client, github, github_login, make_user
) -> None:
    await gh_user("octocat")
    res = await github_login(client, github)
    assert landing(res) == ("/login", {"result": "not_registered", "login": "octocat"})


# ---------------------------------------------------------------- ADMIN_GITHUB_LOGIN


async def test_admin_login_with_empty_allowlist(
    client, make_client, db, github, github_login
) -> None:
    res = await github_login(client, github, user=ADMIN_LOGIN)
    assert landing(res) == ("/signup", {})
    assert (await client.get("/api/auth/signup")).json()["access"] == "admin"
    res = await client.post("/api/auth/signup", json={"display_name": "Boss", **AGREE})
    assert res.json()["user"]["role"] == "admin"

    # ほかの人は入れない
    other = make_client()
    res = await github_login(other, github, user="octocat")
    assert landing(res) == ("/login", {"result": "not_registered", "login": "octocat"})


async def test_admin_login_is_case_insensitive(client, github, github_login) -> None:
    res = await github_login(client, github, user="BOSS")
    assert landing(res) == ("/signup", {})


# ---------------------------------------------------------------- 招待


async def test_invite_flow(client, make_client, db, github, github_login, make_user, login_as):
    admin = await make_user(role=UserRole.ADMIN)
    admin_client = make_client()
    await login_as(admin, client=admin_client)
    created = await admin_client.post("/api/admin/invites", json={"max_uses": 1})
    assert created.status_code == 201
    code = created.json()["code"]
    assert created.json()["url"] == f"http://localhost:3000/invite/{code}"

    info = await client.get(f"/api/auth/invite/{code}")
    assert info.status_code == 200
    assert info.json()["remaining"] == 1
    assert info.json()["invited_by"]["display_name"] == admin.display_name

    res = await github_login(client, github, user="newbie", invite=code)
    assert landing(res) == ("/signup", {})
    assert (await client.get("/api/auth/signup")).json()["access"] == "invite"
    assert (await client.post("/api/auth/signup", json={"display_name": "N", **AGREE})).is_success

    invite = await db.scalar(select(Invite))
    await db.refresh(invite)
    assert invite.used_count == 1
    # 招待で入った人は許可一覧に載る（次のログインは許可一覧で通る）
    entry = await db.scalar(select(AllowlistEntry).where(AllowlistEntry.github_login == "newbie"))
    assert entry is not None and entry.added_by == admin.id

    # 使い切った招待は使えない
    assert (await client.get(f"/api/auth/invite/{code}")).json()["error"]["kind"] == (
        "invite_invalid"
    )
    other = make_client()
    res = await github_login(other, github, user="another", invite=code)
    assert landing(res) == ("/login", {"result": "not_registered", "login": "another"})


async def test_invite_used_up_between_callback_and_signup(
    client, make_client, db, github, github_login, make_user, login_as
) -> None:
    admin = await make_user(role=UserRole.ADMIN)
    admin_client = make_client()
    await login_as(admin, client=admin_client)
    code = (await admin_client.post("/api/admin/invites", json={"max_uses": 1})).json()["code"]
    other = make_client()
    await github_login(client, github, user="first", invite=code)
    await github_login(other, github, user="second", invite=code)
    assert (await client.post("/api/auth/signup", json={"display_name": "1", **AGREE})).is_success
    res = await other.post("/api/auth/signup", json={"display_name": "2", **AGREE})
    assert res.status_code == 409
    assert res.json()["error"]["kind"] == "invite_invalid"


async def test_unknown_invite(client) -> None:
    res = await client.get("/api/auth/invite/nope")
    assert res.status_code == 404
    assert res.json()["error"]["kind"] == "invite_invalid"


# ---------------------------------------------------------------- Organization


async def test_org_member_can_sign_up(client, make_client, db, github, github_login) -> None:
    db.add(ServerSetting(key="github_org", value="acme"))
    await db.commit()
    github.org_members = {"octocat"}
    res = await github_login(client, github, user="octocat")
    assert landing(res) == ("/signup", {})
    assert (await client.get("/api/auth/signup")).json()["access"] == "org"
    assert "GET /orgs/acme/members/octocat" in github.requests

    res = await github_login(make_client(), github, user="stranger")
    assert landing(res) == ("/login", {"result": "not_registered", "login": "stranger"})


async def test_org_from_env(client, app, github, github_login) -> None:
    app.state.settings = app.state.settings.model_copy(update={"GITHUB_ORG": "acme"})
    github.org_members = {"octocat"}
    assert landing(await github_login(client, github)) == ("/signup", {})


# ---------------------------------------------------------------- ログイン中の流れ


async def _age_reauth(db, session) -> None:
    await db.execute(
        update(UserSession)
        .where(UserSession.id == session.id)
        .values(reauth_at=datetime.now(UTC) - timedelta(minutes=6))
    )
    await db.commit()


async def test_reauth_with_github(
    gh_user, client, db, github, github_login, make_user, login_as
) -> None:
    await allow(db, "octocat")
    user = await gh_user("octocat")
    session = await login_as(user)
    await _age_reauth(db, session)

    res = await client.post("/api/me/sessions/revoke-others")
    assert res.status_code == 403
    assert res.json()["error"] == {
        "kind": "reauth_required",
        "message": res.json()["error"]["message"],
        "methods": ["github"],
    }

    res = await github_login(client, github, reauth="1", next="/account?tab=sessions")
    assert landing(res) == ("/account", {"tab": "sessions", "result": "reauthed"})
    assert (await client.post("/api/me/sessions/revoke-others")).status_code == 200
    # 新しいセッションは作らない
    count = len((await db.scalars(select(UserSession))).all())
    assert count == 1


async def test_reauth_with_other_github_account(
    gh_user, client, db, github, github_login, make_user, login_as
) -> None:
    user = await gh_user("octocat")
    await login_as(user)
    res = await github_login(client, github, user="someone", reauth="1")
    assert landing(res) == ("/account", {"result": "github_mismatch"})


async def test_reauth_cancelled_goes_back_to_account(
    gh_user, client, db, github, github_login, make_user, login_as
) -> None:
    user = await gh_user("octocat")
    await login_as(user)
    github.deny = True
    res = await github_login(client, github, reauth="1")
    assert landing(res) == ("/account", {"result": "cancelled"})


async def test_link_github_to_password_account(
    client, make_client, db, github, make_user, login_as
) -> None:
    user = await make_user(password="password-1234", email="pw@example.com")
    await login_as(user)
    res = await client.post("/api/me/github/link", json={"next": "/account"})
    assert res.status_code == 200
    github.user = "linked"
    async with httpx.AsyncClient(transport=github.transport()) as gh:
        back = await gh.get(res.json()["authorize_url"])
    url = urlsplit(back.headers["location"])
    res = await client.get(f"{url.path}?{url.query}")
    assert landing(res) == ("/account", {"result": "linked"})
    me = (await client.get("/api/me")).json()
    assert me["user"]["github"]["login"] == "linked"
    assert me["user"]["has_password"] is True

    assert (await client.post("/api/me/github/link")).json()["error"]["kind"] == "already_linked"


async def link_github(client, github, login: str) -> httpx.Response:
    res = await client.post("/api/me/github/link", json={"next": "/account"})
    assert res.status_code == 200, res.text
    github.user = login
    async with httpx.AsyncClient(transport=github.transport()) as gh:
        back = await gh.get(res.json()["authorize_url"])
    url = urlsplit(back.headers["location"])
    return await client.get(f"{url.path}?{url.query}")


async def test_password_user_keeps_access_after_link(
    client, make_client, db, github, github_login, make_user, login_as
) -> None:
    """一般のパスワードの利用者が連携しても、許可一覧を意識せずに入れる（#101）。"""
    user = await make_user(password="password-1234", email="pw@example.com")
    await login_as(user)
    assert landing(await link_github(client, github, "Linked"))[1] == {"result": "linked"}

    entry = await db.scalar(select(AllowlistEntry).where(AllowlistEntry.github_login == "linked"))
    assert entry is not None
    assert entry.added_by == user.id
    assert entry.note == "GitHub の連携で追加"

    # セッションの延長・パスワードのログイン・GitHub のログインがどれも通る
    assert (await client.post("/api/auth/extend")).status_code == 200
    other = make_client()
    res = await other.post(
        "/api/auth/login", json={"email": "pw@example.com", "password": "password-1234"}
    )
    assert res.status_code == 200, res.text
    assert landing(await github_login(make_client(), github, user="linked"))[0] == "/"


async def test_link_keeps_existing_allowlist_entry(client, db, github, make_user, login_as) -> None:
    await allow(db, "linked")
    await login_as(await make_user(password="password-1234", email="pw@example.com"))
    assert landing(await link_github(client, github, "linked"))[1] == {"result": "linked"}
    rows = (await db.scalars(select(AllowlistEntry))).all()
    assert [(r.github_login, r.note) for r in rows] == [("linked", None)]


async def test_admin_link_does_not_touch_allowlist(client, db, github, make_user, login_as) -> None:
    admin = await make_user(password="password-1234", email="ad@example.com", role=UserRole.ADMIN)
    await login_as(admin)
    assert landing(await link_github(client, github, "linked"))[1] == {"result": "linked"}
    assert (await db.scalars(select(AllowlistEntry))).all() == []


async def test_link_github_in_use(gh_user, client, db, github, make_user, login_as) -> None:
    await gh_user("taken")
    await login_as(await make_user(password="password-1234", email="pw@example.com"))
    res = await client.post("/api/me/github/link")
    github.user = "taken"
    async with httpx.AsyncClient(transport=github.transport()) as gh:
        back = await gh.get(res.json()["authorize_url"])
    url = urlsplit(back.headers["location"])
    res = await client.get(f"{url.path}?{url.query}")
    assert landing(res) == ("/account", {"result": "github_in_use"})


async def test_refresh_github_info(gh_user, client, db, github, make_user, login_as) -> None:
    user = await gh_user(
        "octocat",
        display_name="old",
        github_avatar_url="https://old",
    )
    await login_as(user)
    github.user = "octocat"
    github.profiles["octocat"].update(name="New Name", avatar_url="https://new")
    res = await client.post("/api/me/github/refresh")
    async with httpx.AsyncClient(transport=github.transport()) as gh:
        back = await gh.get(res.json()["authorize_url"])
    url = urlsplit(back.headers["location"])
    assert landing(await client.get(f"{url.path}?{url.query}")) == (
        "/account",
        {"result": "refreshed"},
    )
    me = (await client.get("/api/me")).json()["user"]
    assert me["display_name"] == "New Name"
    assert me["github"]["avatar_url"] == "https://new"


async def test_signed_in_flow_with_lost_session(
    gh_user, client, db, github, github_login, make_user, login_as
) -> None:
    user = await gh_user("octocat")
    session = await login_as(user)
    start = await client.get("/api/auth/github/start", params={"reauth": "1"})
    await db.execute(
        update(UserSession).where(UserSession.id == session.id).values(revoked_at=datetime.now(UTC))
    )
    await db.commit()
    async with httpx.AsyncClient(transport=github.transport()) as gh:
        back = await gh.get(start.headers["location"])
    url = urlsplit(back.headers["location"])
    res = await client.get(f"{url.path}?{url.query}")
    assert landing(res) == ("/login", {"result": "state_invalid"})
