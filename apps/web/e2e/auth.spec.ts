// Phase 2 の完了条件（app-implementation-plan.md）: モックの GitHub でログイン → 初回登録 →
// アカウントのセッション一覧 → ログアウト。加えて「登録されていない」「キャンセル」の表示と、
// 管理者の許可一覧・招待から新しい人が登録できること。
// DB は e2e/run.mjs が毎回空にしてから流す（最初の管理者の初回登録から始まる）。

import { expect, test } from "@playwright/test";
import { ADMIN_LOGIN, completeSignup, loginWithGitHub, setGitHubUser } from "./helpers";

test.describe.configure({ mode: "serial" });

test("GitHub でログイン → 初回登録 → セッション一覧 → ログアウト", async ({ page, browser }) => {
  // ログインしていなければ、元の画面を next に付けてログインへ
  await page.goto("/jobs");
  await expect(page).toHaveURL(/\/login\?next=%2Fjobs$/);
  await expect(page.getByRole("heading", { name: "Atelier にログイン" })).toBeVisible();

  // GitHub（モック）→ 未登録なので初回登録へ
  await setGitHubUser(page.context(), ADMIN_LOGIN);
  await page.getByRole("checkbox", { name: "このブラウザで保つ（30 日）" }).check();
  await page.getByRole("button", { name: "GitHub で続ける" }).click();
  await expect(page).toHaveURL(/\/signup$/);
  await expect(page.getByText(ADMIN_LOGIN, { exact: true })).toBeVisible();
  await expect(page.getByText("最初の管理者")).toBeVisible();
  await expect(page.getByRole("radio", { name: `${ADMIN_LOGIN}@example.com` })).toBeChecked();

  // 同意しないと登録できない（欄のそばに出る）
  await page.getByRole("button", { name: "登録してはじめる" }).click();
  await expect(page.getByText("登録するには、2 つの条件に同意してください。")).toBeVisible();
  await page.getByLabel("表示名").fill("管理者 E2E");
  await completeSignup(page);
  // 戻り先（next）の画面へ
  await expect(page).toHaveURL(/\/jobs$/);

  // 別のブラウザでもう 1 つセッションを作る（登録済みなので初回登録は出ない）
  const other = await browser.newContext();
  const otherPage = await other.newPage();
  await loginWithGitHub(otherPage, ADMIN_LOGIN);
  await expect(otherPage).toHaveURL(/\/$/);

  // アカウントのセッション一覧
  await page.goto("/account");
  await expect(page.getByRole("textbox", { name: "表示名" })).toHaveValue("管理者 E2E");
  const sessions = page.getByRole("table");
  await expect(sessions.getByRole("row")).toHaveCount(3); // 見出し＋2 件
  const current = sessions.getByRole("row").filter({ hasText: "このセッション" });
  await expect(current).toHaveCount(1);
  await expect(current).toContainText("30 日");

  // ほかのセッションを 1 つ切る（本人確認のやり直しは要らない）
  await sessions.getByRole("button", { name: /のセッションを切る$/ }).click();
  await expect(page.getByRole("status").filter({ hasText: "のセッションを切りました。" })).toBeVisible();
  await expect(sessions.getByRole("row")).toHaveCount(2);
  // 切られた側は次の操作でログインへ
  await otherPage.goto("/account");
  await expect(otherPage).toHaveURL(/\/login\?next=%2Faccount$/);
  await other.close();

  // ログアウト（GitHub からは出ないことを添える）
  await page.getByRole("button", { name: "ログアウト" }).click();
  await expect(page).toHaveURL(/\/login\?result=logged_out$/);
  await expect(page.getByRole("main").getByRole("status")).toContainText("ログアウトしました");
  await page.goto("/account");
  await expect(page).toHaveURL(/\/login\?next=%2Faccount$/);
});

test("許可一覧にも招待にも無い GitHub アカウントは「登録されていません」", async ({ page }) => {
  await setGitHubUser(page.context(), "stranger-x");
  await page.goto("/login");
  await page.getByRole("button", { name: "GitHub で続ける" }).click();
  await expect(page).toHaveURL(/\/login\?result=not_registered&login=stranger-x$/);
  await expect(page.getByRole("main").getByRole("alert")).toHaveText(
    "この GitHub アカウント（stranger-x）は、このサーバーの利用者として登録されていません。管理者に連絡してください。",
  );
});

test("GitHub で「キャンセル」したら取りやめた旨を出す", async ({ page }) => {
  await setGitHubUser(page.context(), ADMIN_LOGIN, { deny: true });
  await page.goto("/login");
  await page.getByRole("button", { name: "GitHub で続ける" }).click();
  await expect(page).toHaveURL(/\/login\?result=cancelled$/);
  await expect(page.getByRole("main").getByRole("status")).toHaveText("GitHub でのログインを取りやめました。");
});

test("管理者が許可一覧に足した人・招待した人が登録できる", async ({ page, browser }) => {
  await loginWithGitHub(page, ADMIN_LOGIN);
  await page.goto("/admin");
  await expect(page.getByRole("tab", { name: "利用者" })).toHaveAttribute("aria-selected", "true");
  await expect(page.getByRole("cell", { name: "管理者 E2E", exact: true })).toBeVisible();

  await page.getByRole("tab", { name: "ログインできる人" }).click();
  await page.getByPlaceholder("ユーザー名").fill("user-a");
  await page.getByRole("button", { name: "追加" }).click();
  await expect(page.getByRole("list", { name: "許可一覧" })).toContainText("user-a");

  await page.getByRole("button", { name: "発行" }).click();
  const code = page.locator("code", { hasText: "/invite/" }).first();
  await expect(code).toBeVisible();
  const inviteUrl = await code.textContent();
  expect(inviteUrl).toMatch(/\/invite\//);

  // 許可一覧の人
  const a = await browser.newContext();
  const aPage = await a.newPage();
  await loginWithGitHub(aPage, "user-a", { displayName: "利用者 A" });
  await expect(aPage).toHaveURL(/\/$/);
  await a.close();

  // 招待の人
  const b = await browser.newContext();
  const bPage = await b.newPage();
  await setGitHubUser(b, "invitee-b");
  await bPage.goto(new URL(inviteUrl!).pathname);
  await expect(bPage.getByRole("heading", { name: "Atelier に招待されています" })).toBeVisible();
  await expect(bPage.getByText("管理者 E2E")).toBeVisible();
  await bPage.getByRole("button", { name: "GitHub で続ける" }).click();
  await expect(bPage).toHaveURL(/\/signup$/);
  await expect(bPage.getByText("招待リンクから")).toBeVisible();
  await completeSignup(bPage);
  await b.close();

  // 管理画面に 3 人
  await page.getByRole("tab", { name: "利用者" }).click();
  await page.reload();
  await expect(page.getByRole("table").getByRole("row")).toHaveCount(4);
});
