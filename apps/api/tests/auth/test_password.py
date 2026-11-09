"""パスワードのログイン・失敗の制限・本人確認のやり直し・パスワードの変更と再設定・
ログアウト・セッションの期限と延長。"""

from datetime import UTC, datetime, timedelta

import pytest
from sqlalchemy import func, select, update

from app.core.security import SESSION_COOKIE, hash_token
from app.db.enums import ResetIssuedBy, ResetTokenKind
from app.db.models import (
    AllowlistEntry,
    LoginFailure,
    PasswordResetToken,
    User,
    UserSession,
)

PASSWORD = "correct horse battery"
EMAIL = "alice@example.com"


@pytest.fixture
async def alice(make_user) -> User:
    return await make_user(password=PASSWORD, email=EMAIL, display_name="Alice")


async def login(client, email=EMAIL, password=PASSWORD, **extra):
    return await client.post(
        "/api/auth/login", json={"email": email, "password": password, **extra}
    )


async def set_session(db, session, **values) -> None:
    await db.execute(update(UserSession).where(UserSession.id == session.id).values(**values))
    await db.commit()


def cleared(res) -> bool:
    """Cookie `atelier_session` を消す Set-Cookie があるか。"""
    return any(
        h.startswith(f'{SESSION_COOKIE}=""') and "Max-Age=0" in h
        for h in res.headers.get_list("set-cookie")
    )


def kind(res) -> str:
    return res.json()["error"]["kind"]


# ---------------------------------------------------------------- ログイン


async def test_login_success(client, db, alice) -> None:
    res = await login(client, email="Alice@Example.com", remember=True)
    assert res.status_code == 200, res.text
    body = res.json()
    assert body["user"]["id"] == str(alice.id)
    assert body["user"]["has_password"] is True
    assert body["session"]["remember"] is True
    cookie = res.headers["set-cookie"]
    assert cookie.startswith(f"{SESSION_COOKIE}=") and "HttpOnly" in cookie
    assert "Max-Age=2592000" in cookie  # 30 日
    assert (await client.get("/api/me")).status_code == 200


async def test_normal_session_cookie_has_no_max_age(client, alice) -> None:
    res = await login(client)
    assert "Max-Age" not in res.headers["set-cookie"]
    expires = datetime.fromisoformat(res.json()["session"]["expires_at"])
    assert timedelta(hours=11) < expires - datetime.now(UTC) <= timedelta(hours=12)


async def test_login_failures_look_the_same(client, alice, make_user) -> None:
    await make_user(github_login="ghonly", email="gh@example.com")  # パスワードなし
    wrong = await login(client, password="wrong password!")
    unknown = await login(client, email="nobody@example.com")
    no_password = await login(client, email="gh@example.com")
    for res in (wrong, unknown, no_password):
        assert res.status_code == 401
        assert res.json()["error"] == {
            "kind": "invalid_credentials",
            "message": "メールアドレスかパスワードが違います",
        }
    assert SESSION_COOKIE not in client.cookies


async def test_lock_after_10_failures_for_15_minutes(client, db, alice) -> None:
    for _ in range(10):
        assert (await login(client, password="wrong password!")).status_code == 401
    count = await db.scalar(select(func.count()).select_from(LoginFailure))
    assert count == 10

    # 止まっている間は正しいパスワードでも同じ 401（止まっていることは返さない）
    res = await login(client)
    assert res.status_code == 401
    assert kind(res) == "invalid_credentials"
    assert SESSION_COOKIE not in client.cookies

    # 15 分たてば入れる
    await db.execute(
        update(LoginFailure).values(failed_at=datetime.now(UTC) - timedelta(minutes=15, seconds=1))
    )
    await db.commit()
    assert (await login(client)).status_code == 200
    # 成功で失敗の記録を消す
    assert await db.scalar(select(func.count()).select_from(LoginFailure)) == 0


async def test_lock_is_per_email(client, alice, make_user) -> None:
    await make_user(password=PASSWORD, email="bob@example.com")
    for _ in range(10):
        await login(client, password="wrong password!")
    assert (await login(client, email="bob@example.com")).status_code == 200


async def test_nine_failures_do_not_lock(client, alice) -> None:
    for _ in range(9):
        await login(client, password="wrong password!")
    assert (await login(client)).status_code == 200


async def test_disabled_user_cannot_log_in(client, make_user) -> None:
    await make_user(password=PASSWORD, email=EMAIL, disabled=True)
    res = await login(client)
    assert res.status_code == 403
    assert kind(res) == "disabled"


async def test_github_user_removed_from_allowlist(client, make_user) -> None:
    await make_user(github_login="octocat", password=PASSWORD, email=EMAIL)
    res = await login(client)
    assert res.status_code == 403
    assert kind(res) == "not_registered"
    assert res.json()["error"]["login"] == "octocat"


async def test_login_requires_origin(client, alice) -> None:
    client.headers.pop("Origin")
    res = await login(client)
    assert res.status_code == 403
    assert kind(res) == "origin_not_allowed"


# ---------------------------------------------------------------- ログアウト


async def test_logout(client, db, alice, login_as) -> None:
    session = await login_as(alice)
    res = await client.post("/api/auth/logout")
    assert res.status_code == 204
    assert cleared(res)
    await db.refresh(session)
    assert session.revoked_at is not None
    assert (await client.post("/api/auth/logout")).status_code == 204


# ---------------------------------------------------------------- 期限と延長


async def test_expired_session_is_401(client, db, alice, login_as) -> None:
    session = await login_as(alice)
    await set_session(db, session, expires_at=datetime.now(UTC) - timedelta(seconds=1))
    assert (await client.get("/api/me")).status_code == 401
    assert (await client.post("/api/auth/extend")).status_code == 401


LENGTHS = [(False, timedelta(hours=12)), (True, timedelta(days=30))]


@pytest.mark.parametrize(("remember", "length"), LENGTHS)
async def test_extend(client, db, alice, login_as, remember, length) -> None:
    session = await login_as(alice, remember=remember)
    soon = datetime.now(UTC) + timedelta(minutes=4)
    await set_session(db, session, expires_at=soon, last_used_at=datetime.now(UTC))
    me = (await client.get("/api/me")).json()
    assert datetime.fromisoformat(me["session"]["expires_at"]) == soon

    res = await client.post("/api/auth/extend")
    assert res.status_code == 200
    expires = datetime.fromisoformat(res.json()["session"]["expires_at"])
    assert length - timedelta(minutes=1) < expires - datetime.now(UTC) <= length
    await db.refresh(session)
    assert session.expires_at == expires


async def test_extend_rechecks_allowlist(client, db, gh_user, login_as) -> None:
    db.add(AllowlistEntry(github_login="octocat"))
    await db.commit()
    user = await gh_user("octocat")
    session = await login_as(user, remember=True)
    assert (await client.post("/api/auth/extend")).status_code == 200

    await db.execute(AllowlistEntry.__table__.delete())
    await db.commit()
    res = await client.post("/api/auth/extend")
    assert res.status_code == 401
    assert kind(res) == "access_revoked"
    await db.refresh(session)
    assert session.revoked_at is not None
    assert (await client.get("/api/me")).status_code == 401


async def test_extend_rechecks_disabled(client, db, alice, login_as) -> None:
    await login_as(alice)
    await db.execute(update(User).where(User.id == alice.id).values(disabled_at=datetime.now(UTC)))
    await db.commit()
    assert (await client.post("/api/auth/extend")).status_code == 401


# ---------------------------------------------------------------- 本人確認のやり直し


async def _age_reauth(db, session) -> None:
    await set_session(db, session, reauth_at=datetime.now(UTC) - timedelta(minutes=5, seconds=1))


async def test_reauth_with_password(client, db, alice, login_as) -> None:
    session = await login_as(alice)
    await _age_reauth(db, session)
    for path in ("/api/me/sessions/revoke-others", "/api/me/sessions/revoke-all"):
        res = await client.post(path)
        assert res.status_code == 403
        assert kind(res) == "reauth_required"
        assert res.json()["error"]["methods"] == ["password"]

    res = await client.post("/api/auth/reauth", json={"password": "wrong password!"})
    assert res.status_code == 401
    assert kind(res) == "invalid_credentials"
    assert (await client.get("/api/me")).status_code == 200  # セッションは切らない

    res = await client.post("/api/auth/reauth", json={"password": PASSWORD})
    assert res.status_code == 200
    assert (await client.post("/api/me/sessions/revoke-others")).status_code == 200


async def test_reauth_within_5_minutes_is_skipped(client, db, alice, login_as) -> None:
    session = await login_as(alice)
    await set_session(db, session, reauth_at=datetime.now(UTC) - timedelta(minutes=4))
    assert (await client.post("/api/me/sessions/revoke-others")).status_code == 200


async def test_reauth_without_password(client, gh_user, login_as) -> None:
    await login_as(await gh_user("octocat"))
    res = await client.post("/api/auth/reauth", json={"password": PASSWORD})
    assert res.status_code == 409
    assert kind(res) == "no_password"


async def test_reauth_is_rate_limited(client, db, alice, login_as) -> None:
    await login_as(alice)
    for _ in range(10):
        await client.post("/api/auth/reauth", json={"password": "wrong password!"})
    res = await client.post("/api/auth/reauth", json={"password": PASSWORD})
    assert res.status_code == 401


async def test_revoke_all_signs_out(client, make_client, db, alice, login_as) -> None:
    other = make_client()
    await login_as(alice, client=other)
    await login_as(alice)
    res = await client.post("/api/me/sessions/revoke-all")
    assert res.json() == {"revoked": 2, "signed_out": True}
    assert (await client.get("/api/me")).status_code == 401
    assert (await other.get("/api/me")).status_code == 401


async def test_unlink_github_requires_password_and_reauth(client, db, gh_user, login_as) -> None:
    user = await gh_user("octocat", email=EMAIL)
    session = await login_as(user)
    res = await client.delete("/api/me/github")
    assert res.status_code == 409
    assert kind(res) == "password_required"

    # パスワードを設定（ログインの直後なので本人確認は済み）
    res = await client.post("/api/me/password", json={"new_password": PASSWORD})
    assert res.status_code == 200, res.text

    await _age_reauth(db, session)
    res = await client.delete("/api/me/github")
    assert res.status_code == 403
    assert kind(res) == "reauth_required"
    assert res.json()["error"]["methods"] == ["github", "password"]

    await client.post("/api/auth/reauth", json={"password": PASSWORD})
    res = await client.delete("/api/me/github")
    assert res.status_code == 200
    assert res.json()["user"]["github"] is None


# ---------------------------------------------------------------- パスワードの変更


async def test_change_password(client, make_client, db, alice, login_as) -> None:
    other = make_client()
    await login_as(alice, client=other)
    await login_as(alice)

    res = await client.post("/api/me/password", json={"new_password": "new password 123"})
    assert res.status_code == 422
    assert res.json()["error"]["fields"][0]["loc"] == ["current_password"]

    res = await client.post(
        "/api/me/password",
        json={"current_password": "wrong password!", "new_password": "new password 123"},
    )
    assert res.status_code == 401
    assert kind(res) == "invalid_credentials"

    res = await client.post(
        "/api/me/password", json={"current_password": PASSWORD, "new_password": "short"}
    )
    assert res.status_code == 422
    assert res.json()["error"]["fields"] == [
        {"loc": ["new_password"], "message": "パスワードは 12 文字以上にしてください"}
    ]

    res = await client.post(
        "/api/me/password",
        json={
            "current_password": PASSWORD,
            "new_password": "new password 123",
            "revoke_other_sessions": True,
        },
    )
    assert res.status_code == 200
    assert (await client.get("/api/me")).status_code == 200
    assert (await other.get("/api/me")).status_code == 401
    client.cookies.clear()
    assert (await login(client)).status_code == 401
    assert (await login(client, password="new password 123")).status_code == 200


async def test_set_password_for_github_user(client, db, gh_user, login_as) -> None:
    user = await gh_user("octocat")
    session = await login_as(user)
    await _age_reauth(db, session)
    res = await client.post("/api/me/password", json={"new_password": PASSWORD})
    assert res.status_code == 403
    assert kind(res) == "reauth_required"
    assert res.json()["error"]["methods"] == ["github"]

    await set_session(db, session, reauth_at=datetime.now(UTC))
    res = await client.post("/api/me/password", json={"new_password": PASSWORD})
    assert res.status_code == 409
    assert kind(res) == "email_required"

    assert (await client.patch("/api/me", json={"email": "Octo@Example.com"})).status_code == 200
    assert (await client.post("/api/me/password", json={"new_password": PASSWORD})).is_success
    client.cookies.clear()
    db.add(AllowlistEntry(github_login="octocat"))
    await db.commit()
    assert (await login(client, email="octo@example.com")).status_code == 200


# ---------------------------------------------------------------- 再設定（MAIL_PROVIDER=none）


async def test_forgot_and_reset(client, make_client, app, db, alice, login_as) -> None:
    other = make_client()
    await login_as(alice, client=other)

    res = await client.post("/api/auth/password/forgot", json={"email": "ALICE@example.com"})
    assert res.status_code == 200
    assert res.json() == {"delivery": "none"}

    row = await db.scalar(select(PasswordResetToken))
    assert row is not None
    assert row.user_id == alice.id
    assert row.kind == ResetTokenKind.RESET_LINK
    assert row.issued_by == ResetIssuedBy.SELF
    assert timedelta(minutes=59) < row.expires_at - datetime.now(UTC) <= timedelta(hours=1)
    # DB にはハッシュしか無いので、生のトークンは送るはずだったメール（none の outbox）から読む
    mail = app.state.mailer.outbox[-1]
    assert mail.to == EMAIL
    link = next(w for w in mail.body.split() if "/password/reset/" in w)
    assert link.startswith("http://localhost:3000/password/reset/")
    token = link.rsplit("/", 1)[1]
    assert row.token_hash == hash_token(token)

    info = await client.get(f"/api/auth/password/reset/{token}")
    assert info.status_code == 200
    assert info.json()["email"] == EMAIL

    res = await client.post("/api/auth/password/reset", json={"token": token, "password": "short"})
    assert res.status_code == 422

    res = await client.post(
        "/api/auth/password/reset", json={"token": token, "password": "brand new password"}
    )
    assert res.status_code == 200
    # 1 回限り
    res = await client.post(
        "/api/auth/password/reset", json={"token": token, "password": "another password!"}
    )
    assert res.status_code == 400
    assert kind(res) == "token_invalid"
    assert (await client.get(f"/api/auth/password/reset/{token}")).status_code == 400
    # 既定でほかのセッションを切る
    assert (await other.get("/api/me")).status_code == 401
    assert (await login(client, password="brand new password")).status_code == 200


async def test_forgot_does_not_reveal_registration(client, app, db, alice, gh_user) -> None:
    await gh_user("octocat", email="gh@example.com")
    responses = [
        await client.post("/api/auth/password/forgot", json={"email": e})
        for e in ("nobody@example.com", "gh@example.com", EMAIL)
    ]
    assert {r.status_code for r in responses} == {200}
    assert len({r.text for r in responses}) == 1
    # GitHub だけの人にはリンクではなく「GitHub でログイン」を送る（トークンは作らない）
    assert [m.to for m in app.state.mailer.outbox] == ["gh@example.com", EMAIL]
    assert "GitHub" in app.state.mailer.outbox[0].body
    assert await db.scalar(select(func.count()).select_from(PasswordResetToken)) == 1


async def test_expired_reset_token(client, db, alice, app) -> None:
    await client.post("/api/auth/password/forgot", json={"email": EMAIL})
    token = app.state.mailer.outbox[-1].body.split("/password/reset/")[1].split()[0]
    await db.execute(
        update(PasswordResetToken).values(expires_at=datetime.now(UTC) - timedelta(seconds=1))
    )
    await db.commit()
    res = await client.post(
        "/api/auth/password/reset", json={"token": token, "password": "brand new password"}
    )
    assert res.status_code == 400
    assert kind(res) == "token_invalid"


async def test_reset_with_unknown_token(client) -> None:
    res = await client.post(
        "/api/auth/password/reset", json={"token": "nope", "password": "brand new password"}
    )
    assert res.status_code == 400
    assert kind(res) == "token_invalid"
