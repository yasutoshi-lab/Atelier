import { describe, expect, it } from "vitest";
import {
  githubStartUrl,
  isGithubLogin,
  loginResultNotice,
  parseLoginResult,
  validateConfirm,
  validateDisplayName,
  validateEmail,
  validateNewPassword,
} from "./auth";

describe("検証", () => {
  it("パスワードは 12 文字以上（文字の数で数える）", () => {
    expect(validateNewPassword("")).toMatch(/入れて/);
    expect(validateNewPassword("a".repeat(11))).toMatch(/12 文字以上/);
    expect(validateNewPassword("a".repeat(12))).toBeNull();
    expect(validateNewPassword("あ".repeat(12))).toBeNull();
  });

  it("確認の欄が一致しない", () => {
    expect(validateConfirm("abcdefghijkl", "")).toMatch(/もう一度/);
    expect(validateConfirm("abcdefghijkl", "abcdefghijkm")).toBe("2 つのパスワードが一致しません。");
    expect(validateConfirm("abcdefghijkl", "abcdefghijkl")).toBeNull();
  });

  it("メールアドレスと表示名", () => {
    expect(validateEmail(" ")).toMatch(/入れて/);
    expect(validateEmail("name")).toMatch(/形/);
    expect(validateEmail("name@example.lan")).toBeNull();
    expect(validateDisplayName("  ")).toMatch(/入れて/);
    expect(validateDisplayName("x".repeat(51))).toMatch(/50 文字/);
    expect(validateDisplayName("利用者 Y")).toBeNull();
  });

  it("GitHub のユーザー名の形", () => {
    expect(isGithubLogin("octocat")).toBe(true);
    expect(isGithubLogin("user-a")).toBe(true);
    expect(isGithubLogin("-bad")).toBe(false);
    expect(isGithubLogin("bad--name")).toBe(false);
    expect(isGithubLogin("a".repeat(40))).toBe(false);
    expect(isGithubLogin("<script>")).toBe(false);
  });
});

describe("GitHub から戻ったときの結果", () => {
  it.each([
    ["not_registered", "not_registered"],
    ["disabled", "account_disabled"],
    ["access_denied", "github_cancelled"],
    ["state_mismatch", "invalid_state"],
    ["github_unreachable", "github_unreachable"],
    ["何か別のもの", "invalid_state"],
  ])("?error=%s → %s", (raw, result) => {
    expect(parseLoginResult({ error: raw })).toBe(result);
  });

  it("結果が無ければ null。result= も読む", () => {
    expect(parseLoginResult({})).toBeNull();
    expect(parseLoginResult({ result: "password_reset" })).toBe("password_reset");
  });

  it("5 通りの表示（キャンセルだけは赤くしない）", () => {
    expect(loginResultNotice("not_registered", "octocat")).toMatchObject({ tone: "err", login: "octocat" });
    expect(loginResultNotice("account_disabled").text).toMatch(/無効/);
    expect(loginResultNotice("github_cancelled")).toEqual({ tone: "neutral", text: "GitHub でのログインを取りやめました。" });
    expect(loginResultNotice("invalid_state").text).toBe("ログインをやり直してください。");
    expect(loginResultNotice("github_unreachable").text).toMatch(/メールアドレスでもログインできます/);
  });

  it("ユーザー名の形でない login は出さない", () => {
    expect(loginResultNotice("not_registered", "<b>x</b>").login).toBeNull();
  });
});

describe("githubStartUrl", () => {
  it("next・remember・reauth・invite を付ける", () => {
    expect(githubStartUrl({ next: "/jobs?x=1", remember: true })).toBe(
      "/api/auth/github/start?next=%2Fjobs%3Fx%3D1&remember=1",
    );
    expect(githubStartUrl({ reauth: true, next: "/account?reauth=done" })).toBe(
      "/api/auth/github/start?next=%2Faccount%3Freauth%3Ddone&reauth=1",
    );
    expect(githubStartUrl({ invite: "abc", next: "/" })).toBe("/api/auth/github/start?next=%2F&invite=abc");
  });

  it("外のオリジンの next は / にする", () => {
    expect(githubStartUrl({ next: "//evil.example" })).toBe("/api/auth/github/start?next=%2F");
  });
});
