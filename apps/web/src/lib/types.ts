// Backend の応答の型（app-architecture.md 7 節）。Backend の実装に合わせて各 Phase で足す・直す。
// 正本は apps/api の pydantic のモデル（例: app/router/me.py の MeResponse）。

/** 422 invalid の欄ごとの理由。loc は ["email"] のような欄の位置 */
export type FieldError = {
  loc: Array<string | number>;
  message: string;
};

/**
 * エラーの応答（apps/api/app/core/errors.py）。`kind` は画面の文言の鍵（src/lib/errors.ts）。
 * `message` は開発者向けの説明で、画面にそのまま出さない。
 */
export type ErrorBody = {
  error: {
    kind: string;
    message: string;
    fields?: FieldError[];
  };
};

export type Role = "user" | "admin";

/** GitHub の連携（連携していなければ null） */
export type GitHubLink = { login: string; avatar_url: string | null };

/** 利用者（apps/api/app/router/_schemas.py の UserOut） */
export type UserOut = {
  id: string;
  display_name: string;
  email: string | null;
  role: Role;
  github: GitHubLink | null;
  has_password: boolean;
  /** 管理者が一時パスワードを発行した直後。画面はパスワードの変更へ送る */
  must_change_password: boolean;
  disabled: boolean;
  created_at: string;
  last_login_at: string | null;
};

/** セッション（_schemas.py の SessionInfo） */
export type SessionInfo = {
  id: string;
  /** ISO 8601。期限 5 分前に画面が延長を促す */
  expires_at: string;
  remember: boolean;
  reauth_at: string | null;
};

/** GET /api/me（apps/api/app/router/me.py の MeResponse） */
export type Me = {
  user: UserOut;
  role: Role;
  session: SessionInfo;
  usage?: {
    today: number;
    week: number;
    daily_limit: number | null;
    weekly_limit: number | null;
  };
};

// ── Phase 2（認証・アカウント・管理）。正本は apps/api/app/router/auth.py・me.py・admin.py ──

/** GET /api/auth/signup。初回登録の画面に出す GitHub の情報（署名付きの一時 Cookie から） */
export type SignupInfo = {
  github: { login: string; name: string | null; avatar_url: string | null };
  /** GitHub で確認済みのメールアドレス（主のものが先頭。無ければ空） */
  emails: string[];
  /** 表示名の既定（GitHub の名前、無ければユーザー名） */
  display_name: string;
  /** ログインを許された理由 */
  access: "admin" | "allowlist" | "invite" | "org";
};

/** POST /api/auth/login・signup の応答 */
export type AuthResult = { user: UserOut; session: SessionInfo; next: string };

/** GET /api/auth/invite/{code}（使えないリンクは 404 invite_invalid） */
export type InviteInfo = {
  expires_at: string;
  remaining: number;
  invited_by: { display_name: string; role: Role; avatar_url: string | null } | null;
};

/** POST /api/auth/password/forgot。delivery: none は MAIL_PROVIDER=none（画面は「管理者に連絡」） */
export type ForgotResponse = { delivery: "email" | "none" | string };

/** GET /api/auth/password/reset/{token}（使えないリンクは 400 token_invalid） */
export type ResetInfo = { email: string | null; expires_at: string };

/** GET /api/me/sessions の 1 件（応答は { sessions: [...] }） */
export type SessionItem = {
  id: string;
  current: boolean;
  /** 「Chrome · macOS」の形 */
  device: string;
  user_agent: string | null;
  ip: string | null;
  remember: boolean;
  created_at: string;
  last_used_at: string;
  expires_at: string;
};

/** DELETE /api/me/sessions/{id}・revoke-others・revoke-all の応答 */
export type Revoked = { revoked: number; signed_out: boolean };

/** POST /api/me/github/link・refresh の応答。画面はここへ移る */
export type AuthorizeUrl = { authorize_url: string };

/** GET /api/admin/users の 1 件（応答は { users: [...] }） */
export type AdminUser = UserOut & { usage_today: number; disabled_at: string | null };

export type Actor = { id: string; display_name: string };

/** GET /api/admin/allowlist の 1 件（応答は { entries: [...] }） */
export type AllowlistEntry = {
  github_login: string;
  note: string | null;
  added_by: Actor | null;
  created_at: string;
};

/** GET /api/admin/invites の 1 件（応答は { invites: [...] }）・POST の応答 */
export type AdminInvite = {
  id: string;
  /** 画面の URL（{ALLOWED_ORIGINS[0]}/invite/<code>） */
  url: string;
  code: string;
  expires_at: string;
  max_uses: number;
  used_count: number;
  remaining: number;
  status: "active" | "expired" | "revoked" | "used_up";
  note: string | null;
  created_by: Actor | null;
  created_at: string;
};

/** POST /api/admin/users/{id}/password-reset の応答（画面に 1 度だけ出す） */
export type PasswordResetOut = {
  kind: "temp_password" | "reset_link";
  temp_password?: string | null;
  reset_url?: string | null;
  expires_at?: string | null;
};
