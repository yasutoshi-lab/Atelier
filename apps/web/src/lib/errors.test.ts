import { readdirSync, readFileSync } from "node:fs";
import { join, resolve } from "node:path";
import { describe, expect, it } from "vitest";
import { ApiError } from "./api";
import { describeError, ERROR_IN_CONTEXT, ERROR_MESSAGES, errorMessage, isErrorKind, jobErrorShort } from "./errors";

/**
 * Backend が返す error.kind の一覧（2026-11-10 に apps/api/app を grep して集めた）。
 * - ApiError(<status>, "<kind>", ...)・error_response(<status>, "<kind>", ...)
 * - EditInputError(<欄>, <文>, "<kind>")（service/edit.py。422 の kind になる）
 * - core/errors.py の _KIND_BY_STATUS（HTTPException のステータス → kind）
 * - /login?result=<kind>・/account?result=<kind>（router/auth.py の fail("<kind>")）
 * - JobErrorKind（db/enums.py。ジョブの error.kind）
 * Backend に kind を足したら、ここと ERROR_MESSAGES に足す（下の「走査」のテストが漏れを見つける）。
 */
const BACKEND_KINDS = [
  // core/errors.py・db/session.py・core/signing.py・core/csrf.py
  "unauthenticated",
  "forbidden",
  "not_found",
  "invalid",
  "internal",
  "db_unavailable",
  "secret_unavailable",
  "origin_not_allowed",
  // _KIND_BY_STATUS
  "bad_request",
  "method_not_allowed",
  "conflict",
  "too_large",
  "too_many_requests",
  // router/auth.py・me.py・admin.py・service/login.py
  "access_revoked",
  "already_exists",
  "already_linked",
  "already_registered",
  "cannot_change_self",
  "disabled",
  "email_in_use",
  "email_required",
  "github_not_configured",
  "invalid_credentials",
  "invite_invalid",
  "no_password",
  "not_linked",
  "not_registered",
  "password_required",
  "reauth_required",
  "signup_expired",
  "token_invalid",
  // callback の result
  "cancelled",
  "state_invalid",
  "github_unreachable",
  "github_in_use",
  "github_mismatch",
  // router/jobs.py・images.py・service/jobs.py・service/images.py・service/edit.py
  "queue_full",
  "not_cancellable",
  "not_editable",
  "job_active",
  "not_retryable",
  "unsupported_by_model",
  "model_changed",
  "invalid_image",
  "too_many_images",
  "empty_mark",
  "mark_mismatch",
  // JobErrorKind
  "vram",
  "timeout",
  "server_stopped",
  "server_restart",
  "unknown",
];

// HTTPException の知らないステータスの既定（_KIND_BY_STATUS に無いとき）。unknown の文言でよい
const FALLBACK_KINDS = ["error"];

const API_APP = resolve(__dirname, "../../../api/app");

function pyFiles(dir: string): string[] {
  return readdirSync(dir, { withFileTypes: true }).flatMap((e) => {
    const p = join(dir, e.name);
    if (e.isDirectory()) return e.name === "migrations" || e.name === "__pycache__" ? [] : pyFiles(p);
    return e.name.endsWith(".py") ? [p] : [];
  });
}

/** apps/api/app の .py から kind を拾う（上の BACKEND_KINDS の集め方と同じ）。 */
function scanBackendKinds(): Set<string> {
  const found = new Set<string>();
  const patterns = [
    /ApiError\(\s*(?:\d+|[\w.]+)\s*,\s*"([a-z_]+)"/g,
    /error_response\(\s*\w+\s*,\s*"([a-z_]+)"/g,
    /EditInputError\([^()]*?,[^()]*?,\s*"([a-z_]+)"\s*,?\s*\)/g,
    /\bfail\(\s*"([a-z_]+)"/g,
    /result="([a-z_]+)"/g,
  ];
  for (const file of pyFiles(API_APP)) {
    const src = readFileSync(file, "utf8");
    for (const re of patterns) for (const m of src.matchAll(re)) found.add(m[1]);
    // _KIND_BY_STATUS = { 400: "bad_request", ... }
    const table = src.match(/_KIND_BY_STATUS = \{([^}]*)\}/);
    if (table) for (const m of table[1].matchAll(/\d+:\s*"([a-z_]+)"/g)) found.add(m[1]);
    // class JobErrorKind(StrEnum): VRAM = "vram" ...
    const enumBody = src.match(/class JobErrorKind\(StrEnum\):([\s\S]*?)(?:\n\n\n|\nclass )/);
    if (enumBody) for (const m of enumBody[1].matchAll(/=\s*"([a-z_]+)"/g)) found.add(m[1]);
  }
  // 成功の result（/account?result=reauthed など）は error.kind ではない
  for (const ok of ["reauthed", "linked", "refreshed"]) found.delete(ok);
  return found;
}

describe("errors", () => {
  it("Backend の kind はすべて文言を持つ", () => {
    const missing = BACKEND_KINDS.filter((k) => !Object.hasOwn(ERROR_MESSAGES, k));
    expect(missing).toEqual([]);
  });

  it("apps/api を走査した kind が BACKEND_KINDS にそろっている（Backend に足したら一覧にも足す）", () => {
    const scanned = scanBackendKinds();
    // 走査が空振りしていないこと（apps/api の形が変わったらここで気づく）
    expect(scanned.size).toBeGreaterThan(30);
    const unlisted = [...scanned].filter((k) => !BACKEND_KINDS.includes(k) && !FALLBACK_KINDS.includes(k)).sort();
    expect(unlisted).toEqual([]);
  });

  it("文言は「エラーが発生しました」のような中身の無い文にしない", () => {
    for (const text of [...Object.values(ERROR_MESSAGES), ...Object.values(ERROR_IN_CONTEXT)]) {
      expect(text).not.toMatch(/エラーが発生しました/);
      expect(text).toMatch(/。$/);
    }
  });

  it("VRAM 不足は直し方まで書く（ui-requirements 6.2 の例文）", () => {
    expect(errorMessage("vram")).toBe("VRAM が足りませんでした。参考画像を減らすか、サイズを小さくしてください。");
  });

  it("知らない kind は unknown の文言", () => {
    expect(errorMessage("something_new")).toBe(ERROR_MESSAGES.unknown);
    expect(errorMessage("toString")).toBe(ERROR_MESSAGES.unknown);
    expect(errorMessage("error")).toBe(ERROR_MESSAGES.unknown);
  });

  it("場面の文があれば先に使い、無ければ kind の文", () => {
    expect(errorMessage("invalid_credentials", "reauth")).toBe("パスワードが違います。");
    expect(errorMessage("invalid_credentials")).toBe("メールアドレスかパスワードが違います。");
    expect(errorMessage("disabled", "login")).toBe(ERROR_MESSAGES.disabled);
    expect(errorMessage("unauthenticated", "signup")).toBe(ERROR_MESSAGES.signup_expired);
  });

  it("describeError: kind の文言を出し、Backend の message（開発者向け）は出さない", () => {
    expect(describeError(new ApiError(504, "timeout", "upstream"))).toBe(ERROR_MESSAGES.timeout);
    expect(describeError(new ApiError(500, "internal", "サーバーでエラーが起きました"))).toBe(ERROR_MESSAGES.internal);
    expect(describeError(new ApiError(0, "network", ""))).toBe(ERROR_MESSAGES.network);
    expect(describeError(new Error("bug"))).toBe(ERROR_MESSAGES.unknown);
  });

  it("isErrorKind と jobErrorShort", () => {
    expect(isErrorKind(new ApiError(409, "queue_full", ""), "queue_full", "too_large")).toBe(true);
    expect(isErrorKind(new Error("x"), "queue_full")).toBe(false);
    expect(jobErrorShort("vram")).toBe("VRAM 不足");
    expect(jobErrorShort("nope")).toBe("原因不明");
    expect(jobErrorShort(null)).toBe("原因不明");
  });
});
