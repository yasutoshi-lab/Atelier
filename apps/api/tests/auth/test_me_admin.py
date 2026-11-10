"""GET/PATCH /api/me・セッションの一覧・設定と、管理者の口（利用者・許可一覧・招待）。"""

from datetime import UTC, datetime, timedelta

import pytest
from sqlalchemy import select, update

from app.db.enums import ResetTokenKind, UserRole
from app.db.models import AllowlistEntry, Invite, PasswordResetToken, UserSession
from tests.auth.test_password import cleared

PASSWORD = "correct horse battery"


def kind(res) -> str:
    return res.json()["error"]["kind"]


@pytest.fixture
async def admin(make_user, login_as):
    user = await make_user(role=UserRole.ADMIN, display_name="Admin")
    await login_as(user)
    return user


# ---------------------------------------------------------------- /api/me


async def test_me_shape(client, gh_user, login_as) -> None:
    user = await gh_user(
        "octocat", display_name="Octo", email="o@example.com", github_avatar_url="https://a"
    )
    session = await login_as(user)
    body = (await client.get("/api/me")).json()
    assert body["role"] == "user"
    assert body["user"] == {
        "id": str(user.id),
        "display_name": "Octo",
        "email": "o@example.com",
        "role": "user",
        "github": {"login": "octocat", "avatar_url": "https://a"},
        "has_password": False,
        "must_change_password": False,
        "disabled": False,
        "created_at": body["user"]["created_at"],
        "last_login_at": body["user"]["last_login_at"],
    }
    assert body["session"]["id"] == str(session.id)
    assert datetime.fromisoformat(body["session"]["expires_at"]) == session.expires_at
    assert body["session"]["remember"] is False
    assert body["usage"] == {"today": 0, "week": 0, "daily_limit": None, "weekly_limit": None}


async def test_patch_display_name(client, make_user, login_as) -> None:
    await login_as(await make_user())
    res = await client.patch("/api/me", json={"display_name": "  新しい名前 "})
    assert res.status_code == 200
    assert res.json()["user"]["display_name"] == "新しい名前"
    res = await client.patch("/api/me", json={"display_name": "   "})
    assert res.status_code == 422


async def test_patch_email_requires_reauth_and_is_unique(client, db, make_user, login_as) -> None:
    await make_user(email="taken@example.com")
    session = await login_as(await make_user())
    assert kind(await client.patch("/api/me", json={"email": "taken@example.com"})) == (
        "email_in_use"
    )
    await db.execute(
        update(UserSession)
        .where(UserSession.id == session.id)
        .values(reauth_at=datetime.now(UTC) - timedelta(minutes=10))
    )
    await db.commit()
    res = await client.patch("/api/me", json={"email": "mine@example.com"})
    assert res.status_code == 403
    assert kind(res) == "reauth_required"
    # 表示名だけなら要らない
    assert (await client.patch("/api/me", json={"display_name": "x"})).status_code == 200


async def test_sessions_list_and_revoke_one(client, make_client, make_user, login_as) -> None:
    user = await make_user()
    phone = make_client()
    phone_session = await login_as(user, client=phone)
    current = await login_as(user)
    stranger_session = await login_as(await make_user(), client=make_client())

    body = (await client.get("/api/me/sessions")).json()
    rows = {r["id"]: r for r in body["sessions"]}
    assert set(rows) == {str(phone_session.id), str(current.id)}
    assert rows[str(current.id)]["current"] is True
    assert rows[str(phone_session.id)]["current"] is False
    assert rows[str(current.id)]["ip"] == "127.0.0.1"
    assert rows[str(current.id)]["device"] == "pytest"

    assert (await client.delete(f"/api/me/sessions/{stranger_session.id}")).status_code == 404
    res = await client.delete(f"/api/me/sessions/{phone_session.id}")
    assert res.json() == {"revoked": 1, "signed_out": False}
    assert (await phone.get("/api/me")).status_code == 401

    res = await client.delete(f"/api/me/sessions/{current.id}")
    assert res.json() == {"revoked": 1, "signed_out": True}
    assert cleared(res)


def test_describe_device() -> None:
    from app.router._schemas import describe_device

    mac_chrome = (
        "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 "
        "(KHTML, like Gecko) Chrome/130.0 Safari/537.36"
    )
    iphone = (
        "Mozilla/5.0 (iPhone; CPU iPhone OS 18_0 like Mac OS X) AppleWebKit/605.1.15 "
        "(KHTML, like Gecko) Version/18.0 Mobile/15E148 Safari/604.1"
    )
    assert describe_device(mac_chrome) == "Chrome · macOS"
    assert describe_device(iphone) == "Safari · iOS"
    assert describe_device(None) == "不明な端末"


async def test_settings_roundtrip(client, make_user, login_as) -> None:
    await login_as(await make_user())
    assert (await client.get("/api/me/settings")).json() == {"settings": {}}
    value = {"theme": "dark", "library": {"columns": 6}}
    res = await client.put("/api/me/settings", json={"settings": value})
    assert res.json() == {"settings": value}
    assert (await client.get("/api/me/settings")).json() == {"settings": value}
    res = await client.put("/api/me/settings", json={"settings": {"x": "a" * 20000}})
    assert res.status_code == 413


# ---------------------------------------------------------------- 管理者の口の守り

ADMIN_CALLS = [
    ("GET", "/api/admin/users", None),
    ("PATCH", "/api/admin/users/00000000-0000-0000-0000-000000000000", {"role": "admin"}),
    ("POST", "/api/admin/users/00000000-0000-0000-0000-000000000000/password-reset", None),
    ("GET", "/api/admin/allowlist", None),
    ("POST", "/api/admin/allowlist", {"github_login": "octocat"}),
    ("DELETE", "/api/admin/allowlist/octocat", None),
    ("GET", "/api/admin/invites", None),
    ("POST", "/api/admin/invites", {}),
    ("DELETE", "/api/admin/invites/00000000-0000-0000-0000-000000000000", None),
]


@pytest.mark.parametrize(("method", "path", "body"), ADMIN_CALLS)
async def test_admin_routes_are_forbidden_for_users(
    client, make_user, login_as, method, path, body
) -> None:
    res = await client.request(method, path, json=body)
    assert res.status_code == 401
    await login_as(await make_user())
    res = await client.request(method, path, json=body)
    assert res.status_code == 403
    assert kind(res) == "forbidden"


async def test_admin_write_requires_origin(client, admin) -> None:
    res = await client.post(
        "/api/admin/allowlist",
        json={"github_login": "octocat"},
        headers={"Origin": "http://evil.example"},
    )
    assert res.status_code == 403
    assert kind(res) == "origin_not_allowed"


# ---------------------------------------------------------------- 利用者


async def test_list_and_patch_users(client, make_client, db, admin, make_user, login_as) -> None:
    user = await make_user(display_name="Bob")
    bob = make_client()
    await login_as(user, client=bob)

    users = (await client.get("/api/admin/users")).json()["users"]
    assert [u["display_name"] for u in users] == ["Admin", "Bob"]
    assert users[1]["usage_today"] == 0

    res = await client.patch(f"/api/admin/users/{user.id}", json={"role": "admin"})
    assert res.json()["role"] == "admin"

    res = await client.patch(f"/api/admin/users/{user.id}", json={"disabled": True})
    assert res.json()["disabled"] is True
    assert (await bob.get("/api/me")).status_code == 401
    sessions = (await db.scalars(select(UserSession).where(UserSession.user_id == user.id))).all()
    assert all(s.revoked_at is not None for s in sessions)

    res = await client.patch(f"/api/admin/users/{user.id}", json={"disabled": False})
    assert res.json()["disabled"] is False

    assert kind(await client.patch(f"/api/admin/users/{admin.id}", json={"role": "user"})) == (
        "cannot_change_self"
    )
    assert kind(await client.patch(f"/api/admin/users/{admin.id}", json={"disabled": True})) == (
        "cannot_change_self"
    )
    missing = "/api/admin/users/00000000-0000-0000-0000-000000000000"
    assert (await client.patch(missing, json={})).status_code == 404


async def test_temp_password(client, make_client, db, admin, gh_user, login_as) -> None:
    user = await gh_user("octocat", email="octo@example.com")
    db.add(AllowlistEntry(github_login="octocat"))
    await db.commit()
    old = make_client()
    await login_as(user, client=old)

    res = await client.post(f"/api/admin/users/{user.id}/password-reset")
    assert res.status_code == 200
    temp = res.json()["temp_password"]
    assert res.json()["kind"] == "temp_password" and len(temp) >= 12
    assert (await old.get("/api/me")).status_code == 401
    row = await db.scalar(select(PasswordResetToken))
    assert row.kind == ResetTokenKind.TEMP_PASSWORD and row.issued_by_user_id == admin.id

    fresh = make_client()
    res = await fresh.post("/api/auth/login", json={"email": "octo@example.com", "password": temp})
    assert res.status_code == 200
    assert res.json()["user"]["must_change_password"] is True
    res = await fresh.post(
        "/api/me/password", json={"current_password": temp, "new_password": PASSWORD}
    )
    assert res.status_code == 200
    assert (await fresh.get("/api/me")).json()["user"]["must_change_password"] is False


async def test_admin_reset_link(client, admin, make_user) -> None:
    user = await make_user(password=PASSWORD, email="x@example.com")
    res = await client.post(
        f"/api/admin/users/{user.id}/password-reset", json={"kind": "reset_link"}
    )
    url = res.json()["reset_url"]
    assert url.startswith("http://localhost:3000/password/reset/")
    token = url.rsplit("/", 1)[1]
    assert (await client.get(f"/api/auth/password/reset/{token}")).status_code == 200


async def test_password_reset_needs_email(client, admin, make_user) -> None:
    user = await make_user(github_login="noemail")
    res = await client.post(f"/api/admin/users/{user.id}/password-reset")
    assert res.status_code == 409
    assert kind(res) == "email_required"


# ---------------------------------------------------------------- 許可一覧


async def test_allowlist_crud(client, admin) -> None:
    res = await client.post("/api/admin/allowlist", json={"github_login": "OctoCat", "note": "a"})
    assert res.status_code == 201
    assert res.json()["github_login"] == "octocat"
    assert res.json()["added_by"]["display_name"] == "Admin"
    dup = await client.post("/api/admin/allowlist", json={"github_login": "octocat"})
    assert dup.status_code == 409 and kind(dup) == "already_exists"
    for bad in ("-bad", "has space", "a" * 40, ""):
        res = await client.post("/api/admin/allowlist", json={"github_login": bad})
        assert res.status_code == 422, bad

    entries = (await client.get("/api/admin/allowlist")).json()["entries"]
    assert [e["github_login"] for e in entries] == ["octocat"]

    assert (await client.delete("/api/admin/allowlist/OCTOCAT")).status_code == 204
    assert (await client.delete("/api/admin/allowlist/octocat")).status_code == 404


async def test_removing_from_allowlist_revokes_sessions(
    client, make_client, admin, gh_user, login_as
) -> None:
    await client.post("/api/admin/allowlist", json={"github_login": "octocat"})
    octo = make_client()
    await login_as(await gh_user("octocat"), client=octo)
    assert (await octo.get("/api/me")).status_code == 200
    await client.delete("/api/admin/allowlist/octocat")
    assert (await octo.get("/api/me")).status_code == 401


# ---------------------------------------------------------------- 招待


async def test_invites_crud(client, db, admin) -> None:
    res = await client.post(
        "/api/admin/invites", json={"expires_in_days": 3, "max_uses": 2, "note": " 研究室 "}
    )
    assert res.status_code == 201
    invite = res.json()
    assert invite["status"] == "active"
    assert invite["remaining"] == 2
    assert invite["note"] == "研究室"
    assert invite["created_by"]["display_name"] == "Admin"

    listed = (await client.get("/api/admin/invites")).json()["invites"]
    assert [i["url"] for i in listed] == [invite["url"]]  # 一覧からも同じリンクを出せる

    assert (await client.get(f"/api/auth/invite/{invite['code']}")).status_code == 200
    assert (await client.delete(f"/api/admin/invites/{invite['id']}")).status_code == 204
    assert (await client.get(f"/api/auth/invite/{invite['code']}")).status_code == 404
    assert (await client.get("/api/admin/invites")).json()["invites"][0]["status"] == "revoked"

    res = await client.post("/api/admin/invites", json={"max_uses": 0})
    assert res.status_code == 422


async def test_expired_invite(client, db, admin) -> None:
    invite = (await client.post("/api/admin/invites", json={})).json()
    await db.execute(update(Invite).values(expires_at=datetime.now(UTC) - timedelta(seconds=1)))
    await db.commit()
    assert (await client.get(f"/api/auth/invite/{invite['code']}")).status_code == 404
    assert (await client.get("/api/admin/invites")).json()["invites"][0]["status"] == "expired"
