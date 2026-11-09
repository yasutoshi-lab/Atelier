import { expect, type BrowserContext, type Page } from "@playwright/test";

/** モックの GitHub のオリジン（e2e/run.mjs が Backend の GITHUB_OAUTH_URL に渡すもの） */
export const MOCK_GITHUB = new URL(process.env.E2E_MOCK_GITHUB_URL ?? "http://127.0.0.1:8201");
/** 最初の管理者（run.mjs が ADMIN_GITHUB_LOGIN に渡すもの） */
export const ADMIN_LOGIN = process.env.E2E_ADMIN_LOGIN ?? "e2e-admin";

/** モックの GitHub で「ログインしている人」をブラウザごとに決める（mock_github.py の Cookie）。 */
export async function setGitHubUser(context: BrowserContext, login: string, opts: { deny?: boolean } = {}) {
  const cookies = [{ name: "mock_github_user", value: login, domain: MOCK_GITHUB.hostname, path: "/" }];
  await context.clearCookies({ domain: MOCK_GITHUB.hostname });
  if (opts.deny) cookies.push({ name: "mock_github_deny", value: "1", domain: MOCK_GITHUB.hostname, path: "/" });
  await context.addCookies(cookies);
}

/** GitHub でログインする。初回登録の画面に来たら、同意して登録する。終わったら / か next の画面。 */
export async function loginWithGitHub(page: Page, login: string, opts: { next?: string; displayName?: string } = {}) {
  await setGitHubUser(page.context(), login);
  await page.goto(opts.next ? `/login?next=${encodeURIComponent(opts.next)}` : "/login");
  await page.getByRole("button", { name: "GitHub で続ける" }).click();
  await page.waitForURL(
    (u) =>
      u.host !== MOCK_GITHUB.host &&
      !u.pathname.startsWith("/api/") &&
      (u.pathname !== "/login" || u.searchParams.has("result")),
  );
  if (new URL(page.url()).pathname === "/signup") await completeSignup(page, opts.displayName);
}

export async function completeSignup(page: Page, displayName?: string) {
  await expect(page.getByRole("heading", { name: "Atelier へようこそ" })).toBeVisible();
  if (displayName) await page.getByLabel("表示名").fill(displayName);
  await page.getByRole("checkbox", { name: /Qwen Research License/ }).check();
  await page.getByRole("checkbox", { name: /責任は、自分が負う/ }).check();
  await page.getByRole("button", { name: "登録してはじめる" }).click();
  await page.waitForURL((u) => u.pathname !== "/signup");
}
