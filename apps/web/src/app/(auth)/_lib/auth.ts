// ログイン系の画面とアカウント画面が使う決まりごと（ui-requirements 4 節、app-architecture 5.4 節）。
// 画面を持たない純粋な関数だけを置く（単体テストは auth.test.ts）。

import { ERROR_MESSAGES, errorMessage } from "@/lib/errors";
import { safeNext } from "@/lib/routes";

/** パスワードの決まり（12 文字以上。種類は問わない）。 */
export const PASSWORD_MIN_LENGTH = 12;
export const PASSWORD_RULE = "12 文字以上。文字の種類は問いません。貼り付けとパスワード管理ツールが使えます。";
export const DISPLAY_NAME_MAX = 50;

/** 新しいパスワードの検証。問題なければ null。 */
export function validateNewPassword(password: string): string | null {
  if (!password) return "パスワードを入れてください。";
  if (Array.from(password).length < PASSWORD_MIN_LENGTH) return "12 文字以上にしてください。";
  return null;
}

/** 確認の欄の検証。 */
export function validateConfirm(password: string, confirm: string): string | null {
  if (!confirm) return "もう一度入れてください。";
  if (password !== confirm) return "2 つのパスワードが一致しません。";
  return null;
}

/** メールアドレスの検証（形だけ。届くかは見ない）。 */
export function validateEmail(email: string): string | null {
  const v = email.trim();
  if (!v) return "メールアドレスを入れてください。";
  if (!/^[^\s@]+@[^\s@]+$/.test(v)) return "メールアドレスの形になっていません（例: name@example.com）。";
  return null;
}

/** 表示名の検証。 */
export function validateDisplayName(name: string): string | null {
  const v = name.trim();
  if (!v) return "表示名を入れてください。";
  if (Array.from(v).length > DISPLAY_NAME_MAX) return `表示名は ${DISPLAY_NAME_MAX} 文字までにしてください。`;
  return null;
}

/** GitHub のユーザー名の形（英数字とハイフン、39 文字まで。先頭・末尾・連続のハイフンは不可）。 */
export function isGithubLogin(login: string): boolean {
  return /^[A-Za-z0-9](?:[A-Za-z0-9]|-(?=[A-Za-z0-9])){0,38}$/.test(login);
}

// ── GitHub から戻ったときの結果（ui-requirements 4.2 の 5 通り）──

export type LoginResult =
  | "not_registered"
  | "account_disabled"
  | "github_cancelled"
  | "invalid_state"
  | "github_unreachable"
  | "github_not_configured"
  | "password_reset"
  | "logged_out";

/** Backend が `/login?error=` に付ける値の別名（GitHub の access_denied など）を画面の結果にまとめる。 */
const RESULT_ALIASES: Record<string, LoginResult> = {
  not_registered: "not_registered",
  disabled: "account_disabled",
  account_disabled: "account_disabled",
  cancelled: "github_cancelled",
  github_cancelled: "github_cancelled",
  access_denied: "github_cancelled",
  invalid_state: "invalid_state",
  state_invalid: "invalid_state",
  state_mismatch: "invalid_state",
  expired: "invalid_state",
  github_unreachable: "github_unreachable",
  unreachable: "github_unreachable",
  github_not_configured: "github_not_configured",
  password_reset: "password_reset",
  logged_out: "logged_out",
};

/** `?error=`（無ければ `?result=`）から結果を決める。知らない値は「やり直し」。 */
export function parseLoginResult(params: { error?: string | null; result?: string | null }): LoginResult | null {
  const raw = params.error ?? params.result;
  if (!raw) return null;
  return RESULT_ALIASES[raw] ?? "invalid_state";
}

export type ResultNotice = { tone: "err" | "neutral" | "ok"; text: string; login?: string | null };

/** not_registered の文の、「この GitHub アカウント（octocat）は、」に続く部分。 */
export const NOT_REGISTERED_TAIL = ERROR_MESSAGES.not_registered.replace(/^この GitHub アカウントは、/, "");

/**
 * 結果の表示（文言と色）。失敗の文言は src/lib/errors.ts の kind の文。
 * not_registered は GitHub のユーザー名を添える（管理者が追加できるように）ので、text は
 * 「この GitHub アカウント（…）は、」に続く部分（NOT_REGISTERED_TAIL）。
 */
export function loginResultNotice(result: LoginResult, login?: string | null): ResultNotice {
  switch (result) {
    case "not_registered":
      return { tone: "err", text: NOT_REGISTERED_TAIL, login: login && isGithubLogin(login) ? login : null };
    case "account_disabled":
      return { tone: "err", text: errorMessage("disabled") };
    case "github_cancelled":
      return { tone: "neutral", text: errorMessage("cancelled") };
    case "github_unreachable":
      return { tone: "err", text: errorMessage("github_unreachable", "login") };
    case "github_not_configured":
      return { tone: "neutral", text: errorMessage("github_not_configured") };
    case "password_reset":
      return { tone: "ok", text: "パスワードを変えました。新しいパスワードでログインしてください。" };
    case "logged_out":
      return { tone: "neutral", text: "ログアウトしました。GitHub からはログアウトしていません。" };
    case "invalid_state":
    default:
      return { tone: "err", text: errorMessage("state_invalid") };
  }
}

/** GitHub のログインを始める URL（Backend が state を Cookie に置いて github.com へ送る）。 */
export function githubStartUrl(opts: {
  next?: string | null;
  remember?: boolean;
  reauth?: boolean;
  invite?: string | null;
  link?: boolean;
}): string {
  const q = new URLSearchParams();
  if (opts.next != null) q.set("next", safeNext(opts.next));
  if (opts.remember) q.set("remember", "1");
  if (opts.reauth) q.set("reauth", "1");
  if (opts.link) q.set("link", "1");
  if (opts.invite) q.set("invite", opts.invite);
  const s = q.toString();
  return `/api/auth/github/start${s ? `?${s}` : ""}`;
}

/** 画面の移動（テストで差し替えるために包む）。GitHub の認可へは画面ごと移る。 */
export const navigation = {
  assign(url: string): void {
    window.location.assign(url);
  },
};
