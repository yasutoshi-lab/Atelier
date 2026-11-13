"""ログイン・初回登録・セッション・パスワードの再設定（設計 5.4 節・7 節の /api/auth/*）。

認証なしで触れる口（設計 10 節）。POST はどれも Origin の照合（CSRF）を通る。

## GitHub のログインの流れ

1. 画面が `GET /api/auth/github/start?next=&remember=&reauth=&invite=` へ移る
   → state を一時 Cookie `atelier_oauth` に置いて `{GITHUB_OAUTH_URL}/login/oauth/authorize` へ 302
2. GitHub が `GET /api/auth/github/callback?code=&state=` へ戻す → 結果に応じて画面へ 302

callback の行き先（`{app_origin}` からの相対。app/config.py）:

| 結果 | 行き先 |
|---|---|
| 登録済み・許可あり | `next`（既定 `/`）。Cookie `atelier_session` を付ける |
| 未登録・許可あり | `/signup`。一時 Cookie `atelier_signup` を付ける |
| 許可一覧にも招待にも無い | `/login?result=not_registered&login=<GitHub のユーザー名>` |
| 無効化されている | `/login?result=disabled` |
| state が合わない・期限切れ・コードが無効 | `/login?result=state_invalid` |
| GitHub で「キャンセル」 | `/login?result=cancelled` |
| github.com・api.github.com に届かない | `/login?result=github_unreachable` |
| GITHUB_CLIENT_ID・SECRET が無い | `/login?result=github_not_configured`（start の時点で） |

ログイン中に始めた流れ（reauth・link・refresh）は `/login` ではなく `next`（既定 `/account`）へ
戻し、上の失敗の kind（cancelled・state_invalid・github_unreachable）に加えて
`result=reauthed|linked|refreshed`（成功）・`github_mismatch`（連携している GitHub と違う）・
`github_in_use`（ほかの利用者が連携済み）・`already_linked` を付ける。セッションが切れていたら
`/login?result=state_invalid`。
"""

import hmac
import uuid
from datetime import datetime
from typing import Annotated, Any

from fastapi import APIRouter, Depends, Request, Response
from fastapi.responses import RedirectResponse
from pydantic import BaseModel, Field, field_validator
from sqlalchemy import select

from app.config import Settings
from app.core.deps import AppSettings, CurrentSession, CurrentUser, DbSession
from app.core.errors import ApiError
from app.core.github import (
    GitHubBadCode,
    GitHubClient,
    GitHubIdentity,
    GitHubUnavailable,
    get_github,
)
from app.core.mailer import Mailer, get_mailer
from app.core.password import hash_password, needs_rehash, validate_password, verify_password
from app.core.security import (
    clear_session_cookie,
    create_session,
    hash_token,
    session_lifetime,
    set_session_cookie,
    utcnow,
)
from app.db.enums import ResetIssuedBy, ResetTokenKind, UserRole
from app.db.models import PasswordResetToken, User
from app.router._oauth import (
    clear_oauth_cookie,
    clear_signup_cookie,
    client_ip,
    new_oauth_state,
    optional_session,
    page_url,
    read_oauth_state,
    read_signup,
    redirect,
    safe_next,
    set_oauth_cookie,
    set_signup_cookie,
)
from app.router._schemas import (
    Ok,
    SessionInfo,
    UserOut,
    invalid_field,
    session_info,
    user_out,
)
from app.service.accounts import (
    invalidate_reset_tokens,
    issue_reset_link,
    revoke_sessions,
    set_password,
)
from app.service.login import (
    Access,
    add_to_allowlist,
    clear_failures,
    decide_access,
    failure_key,
    find_invite,
    github_org,
    is_admin_login,
    is_locked,
    record_failure,
    still_permitted,
    use_invite,
)

router = APIRouter(prefix="/api/auth", tags=["auth"])

GitHub = Annotated[GitHubClient, Depends(get_github)]
MailerDep = Annotated[Mailer, Depends(get_mailer)]

INVALID_CREDENTIALS = "メールアドレスかパスワードが違います"


async def begin_oauth(
    db: DbSession,
    settings: Settings,
    github: GitHubClient,
    *,
    mode: str,
    next_path: str | None = None,
    remember: bool = False,
    invite: str | None = None,
    user_id: uuid.UUID | None = None,
) -> tuple[str, str]:
    """(GitHub の認可の URL, Cookie `atelier_oauth` の値)。me の link・refresh も使う。"""
    state, cookie = new_oauth_state(
        settings,
        mode=mode,
        next_path=next_path,
        remember=remember,
        invite=invite,
        user_id=str(user_id) if user_id else None,
    )
    org = await github_org(db, settings) if mode == "login" else ""
    return github.authorize_url(state, org=org), cookie


# ---------------------------------------------------------------- GitHub


@router.get("/github/start", response_class=RedirectResponse, status_code=302)
async def github_start(
    request: Request,
    db: DbSession,
    settings: AppSettings,
    github: GitHub,
    next: str | None = None,
    remember: bool = False,
    reauth: bool = False,
    invite: str | None = None,
) -> RedirectResponse:
    """GitHub の認可の画面へ送る。`reauth=1` はログイン中の本人確認のやり直し。"""
    if not github.configured:
        return redirect(page_url(settings, "/login", result="github_not_configured"))
    mode, user_id = "login", None
    if reauth:
        session = await optional_session(request, db, settings)
        if session is not None:
            mode, user_id = "reauth", session.user_id
    url, cookie = await begin_oauth(
        db,
        settings,
        github,
        mode=mode,
        next_path=safe_next(next, "") or None,
        remember=remember,
        invite=invite[:128] if invite else None,
        user_id=user_id,
    )
    res = redirect(url)
    set_oauth_cookie(res, settings, cookie)
    return res


@router.get("/github/callback", response_class=RedirectResponse, status_code=302)
async def github_callback(
    request: Request,
    db: DbSession,
    settings: AppSettings,
    github: GitHub,
    code: str | None = None,
    state: str | None = None,
    error: str | None = None,
) -> RedirectResponse:
    data = read_oauth_state(request, settings)
    mode = data["mode"] if data else "login"
    fail_page = "/login" if mode == "login" else safe_next(data and data.get("next"), "/account")

    def finish(url: str) -> RedirectResponse:
        res = redirect(url)
        clear_oauth_cookie(res, settings)
        return res

    def fail(kind: str, *, page: str = fail_page, **query: str) -> RedirectResponse:
        return finish(page_url(settings, page, result=kind, **query))

    if data is None or not state or not hmac.compare_digest(state, data["nonce"]):
        return fail("state_invalid", page="/login")
    if error:
        return fail("cancelled" if error == "access_denied" else "state_invalid")
    if not code:
        return fail("state_invalid")

    try:
        token = await github.exchange_code(code)
        identity = await github.fetch_identity(token)
    except GitHubBadCode:
        return fail("state_invalid")
    except GitHubUnavailable:
        return fail("github_unreachable")

    if mode != "login":
        return await _callback_signed_in(request, db, settings, data, identity, fail, finish)

    user = await db.scalar(select(User).where(User.github_id == identity.id))
    if user is not None and user.disabled_at is not None:
        return fail("disabled")

    async def org_member(org: str) -> bool:
        return await github.is_org_member(token, org, identity.login)

    try:
        access, invite = await decide_access(
            db,
            settings,
            identity.login,
            user=user,
            invite_code=data.get("invite"),
            org_member=org_member,
        )
    except GitHubUnavailable:
        return fail("github_unreachable")
    if access is None:
        return fail("not_registered", login=identity.login)

    next_path = safe_next(data.get("next"))
    if user is None:
        res = finish(page_url(settings, "/signup"))
        set_signup_cookie(
            res,
            settings,
            {
                "github_id": identity.id,
                "login": identity.login,
                "name": identity.name,
                "avatar_url": identity.avatar_url,
                "emails": identity.emails,
                "access": access.value,
                "invite_id": str(invite.id) if invite else None,
                "next": next_path,
                "remember": bool(data.get("remember")),
            },
        )
        return res

    if access == Access.INVITE and invite is not None:
        await use_invite(db, invite.id, identity.login)
    # ユーザー名の変更は追う（許可一覧の照合に使うため）。アバターと名前は「取り直す」でだけ変える
    user.github_login = identity.login
    session_token, session = await create_session(
        db,
        user,
        settings=settings,
        remember=bool(data.get("remember")),
        user_agent=request.headers.get("user-agent"),
        ip=client_ip(request),
    )
    res = finish(page_url(settings, next_path))
    set_session_cookie(res, session_token, session, settings)
    return res


async def _callback_signed_in(
    request: Request,
    db: DbSession,
    settings: Settings,
    data: dict[str, Any],
    identity: GitHubIdentity,
    fail: Any,
    finish: Any,
) -> RedirectResponse:
    """ログイン中に始めた流れ（reauth・link・refresh）。"""
    session = await optional_session(request, db, settings)
    if session is None or str(session.user_id) != data.get("uid"):
        return fail("state_invalid", page="/login")
    user: User = request.state.user
    mode = data["mode"]
    done = safe_next(data.get("next"), "/account")

    if mode == "link":
        if user.github_id is not None:
            return fail("already_linked")
        other = await db.scalar(select(User.id).where(User.github_id == identity.id))
        if other is not None:
            return fail("github_in_use")
        user.github_id = identity.id
        user.github_login = identity.login
        user.github_avatar_url = identity.avatar_url
        # 連携した利用者は、許可一覧（か管理者・Organization）が無いと入れなくなる
        # （still_permitted・decide_access）。連携できるのはログイン中の本人なので、
        # 招待で登録した人と同じく許可一覧に足し、本人に許可一覧を意識させない（#101）
        if user.role != UserRole.ADMIN and not is_admin_login(settings, identity.login):
            await add_to_allowlist(db, identity.login, added_by=user.id, note="GitHub の連携で追加")
        return finish(page_url(settings, done, result="linked"))

    if user.github_id != identity.id:
        return fail("github_mismatch")
    user.github_login = identity.login
    if mode == "refresh":
        user.github_avatar_url = identity.avatar_url
        user.display_name = (identity.name or identity.login)[:100]
        return finish(page_url(settings, done, result="refreshed"))
    session.reauth_at = utcnow()
    return finish(page_url(settings, done, result="reauthed"))


# ---------------------------------------------------------------- 初回登録


class SignupGitHub(BaseModel):
    login: str
    name: str | None
    avatar_url: str | None


class SignupInfo(BaseModel):
    github: SignupGitHub
    # GitHub で確認済みのメール（主のものが先頭）。選ばせる。空なら登録はメールなし
    emails: list[str]
    # 表示名の既定（GitHub の名前、無ければユーザー名）
    display_name: str
    # 許可の理由: admin / allowlist / invite / org
    access: Access


def _pending_signup(request: Request, settings: Settings) -> dict[str, Any]:
    data = read_signup(request, settings)
    if data is None:
        raise ApiError(
            401, "signup_expired", "初回登録の期限が切れました。GitHub でログインし直してください"
        )
    return data


@router.get("/signup")
async def get_signup(request: Request, settings: AppSettings) -> SignupInfo:
    """初回登録の画面に出す GitHub の情報（一時 Cookie `atelier_signup` から）。"""
    data = _pending_signup(request, settings)
    return SignupInfo(
        github=SignupGitHub(login=data["login"], name=data["name"], avatar_url=data["avatar_url"]),
        emails=data["emails"],
        display_name=(data["name"] or data["login"])[:100],
        access=Access(data["access"]),
    )


class SignupIn(BaseModel):
    display_name: str = Field(min_length=1, max_length=100)
    email: str | None = None
    agree_license: bool
    agree_responsibility: bool

    @field_validator("display_name")
    @classmethod
    def _strip(cls, value: str) -> str:
        value = value.strip()
        if not value:
            raise ValueError("表示名を入れてください")
        return value


class AuthResult(BaseModel):
    user: UserOut
    session: SessionInfo
    # 画面が次に開くパス
    next: str


@router.post("/signup", status_code=201)
async def signup(
    body: SignupIn, request: Request, response: Response, db: DbSession, settings: AppSettings
) -> AuthResult:
    data = _pending_signup(request, settings)
    fields = [
        {"loc": [name], "message": "同意が必要です"}
        for name in ("agree_license", "agree_responsibility")
        if not getattr(body, name)
    ]
    if fields:
        raise ApiError(422, "invalid", "利用の条件への同意が必要です", extra={"fields": fields})
    email = body.email.strip().lower() if body.email else None
    if email is not None and email not in data["emails"]:
        raise invalid_field("email", "GitHub で確認済みのメールアドレスから選んでください")

    if await db.scalar(select(User.id).where(User.github_id == data["github_id"])) is not None:
        raise ApiError(409, "already_registered", "この GitHub アカウントは登録済みです")
    if email and await db.scalar(select(User.id).where(User.email == email)) is not None:
        raise ApiError(409, "email_in_use", "このメールアドレスはほかの利用者が使っています")
    if data["access"] == Access.INVITE and not await use_invite(
        db, uuid.UUID(data["invite_id"]), data["login"]
    ):
        raise ApiError(409, "invite_invalid", "招待リンクの期限が切れたか、使い切られました")

    now = utcnow()
    user = User(
        display_name=body.display_name,
        email=email,
        role=UserRole.ADMIN if is_admin_login(settings, data["login"]) else UserRole.USER,
        github_id=data["github_id"],
        github_login=data["login"],
        github_avatar_url=data["avatar_url"],
        agreed_license_at=now,
        agreed_responsibility_at=now,
    )
    db.add(user)
    await db.flush()
    token, session = await create_session(
        db,
        user,
        settings=settings,
        remember=bool(data.get("remember")),
        user_agent=request.headers.get("user-agent"),
        ip=client_ip(request),
    )
    set_session_cookie(response, token, session, settings)
    clear_signup_cookie(response, settings)
    return AuthResult(
        user=user_out(user), session=session_info(session), next=safe_next(data.get("next"))
    )


# ---------------------------------------------------------------- パスワードのログイン


class LoginIn(BaseModel):
    email: str = Field(min_length=1, max_length=320)
    password: str = Field(min_length=1, max_length=1024)
    remember: bool = False


@router.post("/login")
async def login(
    body: LoginIn, request: Request, response: Response, db: DbSession, settings: AppSettings
) -> AuthResult:
    """失敗は 401 `invalid_credentials`（どちらが違うかは言わない）。同じメール宛てに 15 分で
    10 回失敗すると止まるが、止まっていても同じ応答を返す。"""
    key = failure_key(body.email)
    if await is_locked(db, key):
        verify_password(None, body.password)  # 応答時間を揃える
        raise ApiError(401, "invalid_credentials", INVALID_CREDENTIALS)
    user = await db.scalar(select(User).where(User.email == key))
    if not verify_password(user.password_hash if user else None, body.password):
        await record_failure(db, key)
        await db.commit()
        raise ApiError(401, "invalid_credentials", INVALID_CREDENTIALS)
    assert user is not None and user.password_hash is not None
    if user.disabled_at is not None:
        raise ApiError(403, "disabled", "このアカウントは無効になっています")
    if not await still_permitted(db, settings, user):
        raise ApiError(
            403,
            "not_registered",
            "このアカウントは、このサーバーの利用者として登録されていません",
            extra={"login": user.github_login},
        )
    await clear_failures(db, key)
    if needs_rehash(user.password_hash):
        user.password_hash = hash_password(body.password)
    token, session = await create_session(
        db,
        user,
        settings=settings,
        remember=body.remember,
        user_agent=request.headers.get("user-agent"),
        ip=client_ip(request),
    )
    set_session_cookie(response, token, session, settings)
    return AuthResult(user=user_out(user), session=session_info(session), next="/")


@router.post("/logout", status_code=204)
async def logout(request: Request, db: DbSession, settings: AppSettings) -> Response:
    """このセッションだけ消す（GitHub からは出ない）。ログインしていなくても 204。"""
    session = await optional_session(request, db, settings)
    if session is not None:
        session.revoked_at = utcnow()
    res = Response(status_code=204)
    clear_session_cookie(res, settings)
    return res


class ExtendResult(BaseModel):
    session: SessionInfo


@router.post("/extend")
async def extend(
    session: CurrentSession, user: CurrentUser, db: DbSession, settings: AppSettings
) -> ExtendResult:
    """期限を延ばす。許可一覧・無効化を確かめ直し、外れていればセッションを切って
    401 `access_revoked`。"""
    if not await still_permitted(db, settings, user):
        session.revoked_at = utcnow()
        await db.commit()
        raise ApiError(401, "access_revoked", "このアカウントはログインできなくなりました")
    now = utcnow()
    session.last_used_at = now
    session.expires_at = now + session_lifetime(settings, session.remember)
    return ExtendResult(session=session_info(session))


class ReauthIn(BaseModel):
    password: str = Field(min_length=1, max_length=1024)


@router.post("/reauth")
async def reauth(
    body: ReauthIn, session: CurrentSession, user: CurrentUser, db: DbSession
) -> ExtendResult:
    """パスワードでの本人確認のやり直し（GitHub の人は /api/auth/github/start?reauth=1）。
    違えば 401 `invalid_credentials`（失敗の制限はログインと共通）。"""
    if user.password_hash is None:
        raise ApiError(
            409, "no_password", "パスワードが設定されていません。GitHub で確かめてください"
        )
    key = failure_key(user.email or f"user:{user.id}")
    if await is_locked(db, key):
        verify_password(None, body.password)
        raise ApiError(401, "invalid_credentials", "パスワードが違います")
    if not verify_password(user.password_hash, body.password):
        await record_failure(db, key)
        await db.commit()
        raise ApiError(401, "invalid_credentials", "パスワードが違います")
    await clear_failures(db, key)
    session.reauth_at = utcnow()
    return ExtendResult(session=session_info(session))


# ---------------------------------------------------------------- パスワードの再設定


class ForgotIn(BaseModel):
    email: str = Field(min_length=1, max_length=320)


class ForgotResult(BaseModel):
    # email: メールで送る（送った・送るはずだった）
    # none: MAIL_PROVIDER=none（画面は「管理者に連絡」を出す）
    delivery: str


@router.post("/password/forgot")
async def password_forgot(
    body: ForgotIn, db: DbSession, settings: AppSettings, mailer: MailerDep
) -> ForgotResult:
    """応答は登録の有無で変えない。パスワードのある人には再設定リンク（1 時間・1 回）、
    GitHub だけの人には「GitHub でログインします」を送る。"""
    delivery = "email" if mailer.delivers else "none"
    email = failure_key(body.email)
    user = await db.scalar(select(User).where(User.email == email))
    if user is None or user.disabled_at is not None:
        return ForgotResult(delivery=delivery)
    if user.password_hash is None:
        await mailer.send(
            email,
            "Atelier: ログインの方法",
            "このアカウントはパスワードを設定していません。GitHub でログインしてください。\n"
            f"{page_url(settings, '/login')}\n",
        )
        return ForgotResult(delivery=delivery)
    token = await issue_reset_link(db, user, issued_by=ResetIssuedBy.SELF)
    url = page_url(settings, f"/password/reset/{token}")
    await mailer.send(
        email,
        "Atelier: パスワードの再設定",
        "次のリンクから新しいパスワードを設定してください（1 時間のあいだ、1 回だけ使えます）。\n"
        f"{url}\n\n心当たりがなければ、このメールは無視してください。\n",
    )
    return ForgotResult(delivery=delivery)


async def _reset_token(
    db: DbSession, token: str, *, for_update: bool = False
) -> PasswordResetToken:
    stmt = select(PasswordResetToken).where(
        PasswordResetToken.token_hash == hash_token(token),
        PasswordResetToken.kind == ResetTokenKind.RESET_LINK,
    )
    if for_update:
        stmt = stmt.with_for_update()
    row = await db.scalar(stmt) if len(token) <= 128 else None
    if row is None or row.used_at is not None or row.expires_at <= utcnow():
        raise ApiError(400, "token_invalid", "このリンクは使えません。もう一度手続きしてください")
    return row


class ResetInfo(BaseModel):
    email: str | None
    expires_at: datetime


@router.get("/password/reset/{token}")
async def password_reset_info(token: str, db: DbSession) -> ResetInfo:
    """再設定の画面に出す宛先。使えないリンクは 400 `token_invalid`。"""
    row = await _reset_token(db, token)
    user = await db.get(User, row.user_id)
    if user is None or user.disabled_at is not None:
        raise ApiError(400, "token_invalid", "このリンクは使えません。もう一度手続きしてください")
    return ResetInfo(email=user.email, expires_at=row.expires_at)


class ResetIn(BaseModel):
    token: str = Field(min_length=1, max_length=128)
    password: str
    # ほかの端末のセッションをすべて切る（この端末のセッションは残す）
    revoke_other_sessions: bool = True


@router.post("/password/reset")
async def password_reset(
    body: ResetIn, request: Request, db: DbSession, settings: AppSettings
) -> Ok:
    row = await _reset_token(db, body.token, for_update=True)
    user = await db.get(User, row.user_id)
    if user is None or user.disabled_at is not None:
        raise ApiError(400, "token_invalid", "このリンクは使えません。もう一度手続きしてください")
    validate_password(body.password)
    await set_password(db, user, body.password)
    # このリンクとほかの未使用のリンクを使えなくする
    await invalidate_reset_tokens(db, user.id)
    if body.revoke_other_sessions:
        current = await optional_session(request, db, settings)
        keep = current.id if current is not None and current.user_id == user.id else None
        await revoke_sessions(db, user.id, keep=keep)
    if user.email:
        await clear_failures(db, failure_key(user.email))
    return Ok()


# ---------------------------------------------------------------- 招待


class Inviter(BaseModel):
    display_name: str
    role: UserRole
    avatar_url: str | None


class InviteInfo(BaseModel):
    expires_at: datetime
    remaining: int
    invited_by: Inviter | None


@router.get("/invite/{code}")
async def invite_info(code: str, db: DbSession) -> InviteInfo:
    """招待の画面に出す情報。使えない招待（無い・期限切れ・失効・使い切り）は 404
    `invite_invalid`。続けるときは `/api/auth/github/start?invite=<code>`。"""
    invite = await find_invite(db, code)
    if invite is None:
        raise ApiError(404, "invite_invalid", "この招待リンクは使えません")
    inviter = await db.get(User, invite.created_by) if invite.created_by else None
    return InviteInfo(
        expires_at=invite.expires_at,
        remaining=invite.max_uses - invite.used_count,
        invited_by=(
            Inviter(
                display_name=inviter.display_name,
                role=inviter.role,
                avatar_url=inviter.github_avatar_url,
            )
            if inviter
            else None
        ),
    )
