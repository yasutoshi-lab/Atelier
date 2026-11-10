// 画面の撮影（mocks と見比べる用）。E2E_SCREENSHOTS=1 のときだけ流す:
//   pnpm --dir apps/web test:e2e -- --grep 撮影   （run.mjs が E2E_SCREENSHOTS=1 を付ける）
// 出力は e2e/.screens/{pc,mobile}/*.png（git 追跡外）。auth.spec.ts のあとに流す前提（管理者が登録済み）。

import { expect, test, type Page } from "@playwright/test";
import { ADMIN_LOGIN, loginWithGitHub } from "./helpers";

const SIZES = [
  { name: "pc", width: 1440, height: 900 },
  { name: "mobile", width: 390, height: 844 },
] as const;

test.skip(!process.env.E2E_SCREENSHOTS, "E2E_SCREENSHOTS=1 のときだけ撮る");

async function shot(page: Page, dir: string, name: string) {
  await page.waitForLoadState("networkidle");
  // 横にはみ出していないか（モバイル 390 で崩れない）
  const overflow = await page.evaluate(() => document.documentElement.scrollWidth - window.innerWidth);
  expect(overflow, `${dir}/${name} が横にはみ出している`).toBeLessThanOrEqual(0);
  await page.screenshot({ path: `e2e/.screens/${dir}/${name}.png`, fullPage: true });
}

for (const size of SIZES) {
  test(`撮影 ${size.name}`, async ({ browser }) => {
    const context = await browser.newContext({ viewport: { width: size.width, height: size.height }, deviceScaleFactor: 1 });
    const page = await context.newPage();

    // ログイン前の画面
    await page.goto("/login");
    await shot(page, size.name, "06_login");
    await page.goto("/login?result=not_registered&login=octocat");
    await shot(page, size.name, "06_login_not_registered");
    await page.goto("/password/forgot");
    await shot(page, size.name, "10_password_forgot");
    await page.getByLabel("メールアドレス").fill("nobody@example.lan");
    await page.getByRole("button", { name: "再設定のリンクを送る" }).click();
    await expect(page.getByText("このサーバーはメールを送れません")).toBeVisible();
    await shot(page, size.name, "10_password_forgot_nomail");
    await page.goto("/password/reset/not-a-token");
    await expect(page.getByText("このリンクは使えません")).toBeVisible();
    await shot(page, size.name, "11_password_reset_invalid");
    await page.goto("/invite/not-a-code");
    await expect(page.getByText("この招待リンクは使えません")).toBeVisible();
    await shot(page, size.name, "12_invite_expired");

    // 管理者でログインして、招待・初回登録・アカウント・設定・管理
    await loginWithGitHub(page, ADMIN_LOGIN);
    await page.goto("/admin");
    await page.getByRole("tab", { name: "ログインできる人" }).click();
    const user = `shot-${size.name}`;
    await page.getByPlaceholder("ユーザー名").fill(user);
    await page.getByRole("button", { name: "追加" }).click();
    await expect(page.getByText(`${user} を許可一覧に足しました。`)).toBeVisible();
    await page.getByRole("button", { name: "発行" }).click();
    const code = page.locator("code", { hasText: "/invite/" }).first();
    await expect(code).toBeVisible();
    const invite = await code.textContent();
    await shot(page, size.name, "09_admin_access");
    await page.getByRole("tab", { name: "利用者" }).click();
    await page.getByRole("button", { name: /の操作$/ }).first().click();
    await shot(page, size.name, "09_admin_users");
    await page.goto("/account");
    await expect(page.getByRole("table")).toBeVisible();
    await shot(page, size.name, "08_account");
    await page.goto("/settings");
    await shot(page, size.name, "13_settings");

    // 招待（有効）と初回登録は、まだ登録していない人で
    const fresh = await browser.newContext({ viewport: { width: size.width, height: size.height }, deviceScaleFactor: 1 });
    const p2 = await fresh.newPage();
    await p2.goto(new URL(invite!).pathname);
    await expect(p2.getByRole("heading", { name: "Atelier に招待されています" })).toBeVisible();
    await shot(p2, size.name, "12_invite");
    await fresh.addCookies([{ name: "mock_github_user", value: user, domain: "127.0.0.1", path: "/" }]);
    await p2.goto("/login");
    await p2.getByRole("button", { name: "GitHub で続ける" }).click();
    await expect(p2).toHaveURL(/\/signup$/);
    await shot(p2, size.name, "07_signup");
    await fresh.close();
    await context.close();
  });
}
