// モバイル（390×844。iPhone 13 相当の幅・タッチ）で 生成 → ジョブ → ライブラリ → アカウント の流れを通す
// （実装計画 Phase 6、ui-requirements 6.3・6.5 節）。押す部分の大きさも確かめる:
//   - 主な操作のボタンとタブバーは 44×44 px 以上（6.3 節「モバイルの主なボタン」）
//   - それ以外の押せる部分は 24×24 px 以上（WCAG 2.2 の 2.5.8。行の中の文字リンクは除く）
// 起こし方は e2e/run-polish.mjs（モック vLLM・Backend・next dev・db。ログインは tests/seed_session.py の Cookie）。

import { expect, test, type Locator, type Page } from "@playwright/test";

const SESSION = process.env.E2E_SESSION ?? "";
const SHOTS = process.env.E2E_SCREENSHOTS ?? "";

test.skip(!SESSION, "E2E_SESSION（tests.seed_session の出力）が要る。node e2e/run-polish.mjs から流す");

test.use({
  viewport: { width: 390, height: 844 },
  deviceScaleFactor: 3,
  isMobile: true,
  hasTouch: true,
  channel: "chrome",
});

test.beforeEach(async ({ context, baseURL }) => {
  await context.addCookies([
    { name: "atelier_session", value: SESSION, url: baseURL!, httpOnly: true, sameSite: "Lax" },
  ]);
});

const PRIMARY = 44;
// 8×8 の灰色の PNG（参考画像の確認用）
const TINY_PNG =
  "iVBORw0KGgoAAAANSUhEUgAAAAgAAAAICAIAAABLbSncAAAAD0lEQVR4nGNowAEYhpYEAILzYAGc7g8kAAAAAElFTkSuQmCC";
const MINIMUM = 24;

/** 1 つの部品が size×size 以上か。 */
async function expectTapSize(target: Locator, size = PRIMARY) {
  await expect(target).toBeVisible();
  const box = await target.boundingBox();
  expect(box, "見えている部品の大きさが取れない").not.toBeNull();
  expect.soft(Math.round(box!.width), `${await describe(target)} の幅`).toBeGreaterThanOrEqual(size);
  expect.soft(Math.round(box!.height), `${await describe(target)} の高さ`).toBeGreaterThanOrEqual(size);
}

/** 「前の画像」「次の画像」が画像の左右にあり、画像と重ならず、縦長か（#71）。 */
async function expectSidesBeside(scope: Locator, image: Locator) {
  const prev = (await scope.getByRole("button", { name: "前の画像" }).boundingBox())!;
  const next = (await scope.getByRole("button", { name: "次の画像" }).boundingBox())!;
  const img = (await image.boundingBox())!;
  expect(prev.x + prev.width, "「前の画像」が画像の左にある").toBeLessThanOrEqual(img.x + 1);
  expect(next.x, "「次の画像」が画像の右にある").toBeGreaterThanOrEqual(img.x + img.width - 1);
  for (const b of [prev, next]) {
    expect(b.width).toBeGreaterThanOrEqual(PRIMARY);
    expect(b.height, "縦長").toBeGreaterThan(b.width);
  }
}

async function describe(target: Locator): Promise<string> {
  return target.evaluate((el) => {
    const label = el.getAttribute("aria-label") ?? el.textContent?.trim().slice(0, 30) ?? "";
    return `<${el.tagName.toLowerCase()}>「${label}」`;
  });
}

/**
 * 画面に見えている押せる部分（button・リンク・入力の付属）がすべて 24×24 px 以上か（WCAG 2.2 の 2.5.8）。
 * 文の中のリンク（前後に文字が続く inline の a）は 2.5.8 の例外なので除く。
 */
async function expectMinimumTargets(page: Page) {
  const small = await page.evaluate((min) => {
    const out: string[] = [];
    const els = document.querySelectorAll<HTMLElement>(
      'button, a[href], [role="button"], [role="tab"], input[type="checkbox"], input[type="radio"], select, summary',
    );
    for (const el of els) {
      const rect = el.getBoundingClientRect();
      if (rect.width === 0 || rect.height === 0) continue;
      const style = getComputedStyle(el);
      if (style.visibility === "hidden" || el.closest("[hidden], [aria-hidden='true'], dialog:not([open])")) continue;
      // 画面の外（横スクロールの先など）は対象外
      if (rect.bottom < 0 || rect.top > innerHeight * 3 || rect.right < 0 || rect.left > innerWidth) continue;
      // 文の中のリンク
      if (el.tagName === "A" && style.display === "inline") continue;
      // チェックボックス・ラジオはラベルごと押せる（ラベルの大きさで見る）
      let r = rect;
      if (el instanceof HTMLInputElement) {
        const label = el.closest("label") ?? (el.id ? document.querySelector(`label[for="${el.id}"]`) : null);
        if (label) r = label.getBoundingClientRect();
      }
      if (Math.round(r.width) < min || Math.round(r.height) < min) {
        const name = el.getAttribute("aria-label") ?? el.textContent?.trim().slice(0, 24) ?? el.tagName;
        out.push(`${el.tagName.toLowerCase()}「${name}」${Math.round(r.width)}×${Math.round(r.height)}`);
      }
    }
    return out;
  }, MINIMUM);
  expect.soft(small, `${new URL(page.url()).pathname} の 24 px 未満の押せる部分`).toEqual([]);
}

/** 下のタブバー（モバイル）。PC のアイコン列も同じ名前なので、見えているほう */
function tabBar(page: Page) {
  return page.getByRole("navigation", { name: "メイン" }).locator("visible=true");
}

async function shot(page: Page, name: string) {
  if (SHOTS) await page.screenshot({ path: `${SHOTS}/mobile-${name}.png` });
}

test("モバイルで 生成 → ジョブ → ライブラリ → アカウント", async ({ page }) => {
  const before = (await (await page.request.get("/api/me")).json()) as { usage: { today: number; week: number } };

  // ── 生成 ──
  await page.goto("/");
  const tabs = tabBar(page);
  await expect(tabs.getByRole("link")).toHaveCount(6);
  for (const name of ["生成", "編集", "説明", "ジョブ", "ライブラリ", "アカウント"]) {
    await expectTapSize(tabs.getByRole("link", { name }));
  }
  await expect(tabs.getByRole("link", { name: "生成" })).toHaveAttribute("aria-current", "page");
  // タブバーは画面の下端（安全領域の分だけ上がる）
  const barBox = (await tabs.boundingBox())!;
  expect(barBox.y + barBox.height).toBeLessThanOrEqual(844);
  expect(barBox.y + barBox.height).toBeGreaterThan(844 - 4);

  const refFull = page.locator("[data-testid=fullscreen][open]");
  // 参考画像は、軽く触れると全画面で見られる（モバイルの小さな四角にはボタンを置かない）
  await page.locator('input[type="file"][accept^="image/"]').first().setInputFiles({
    name: "ref.png",
    mimeType: "image/png",
    buffer: Buffer.from(TINY_PNG, "base64"),
  });
  const refItem = page.locator("[data-ref-index]").first();
  await expect(refItem).toBeVisible();
  await refItem.tap({ position: { x: 12, y: 28 } }); // 右上の「外す」を避ける
  await expect(refFull).toBeVisible();
  await expect(refFull.getByRole("img", { name: "参考画像 1" })).toBeVisible();
  await refFull.getByRole("button", { name: "閉じる" }).tap();
  await expect(refFull).toBeHidden();
  await refItem.getByRole("button", { name: "参考画像 1 を外す" }).tap();
  await expect(refItem).toBeHidden();

  const prompt = page.getByRole("textbox", { name: "プロンプト" });
  await prompt.fill(`e2e mobile: 雨上がりの路地裏 ${Date.now()}`);
  const submit = page.getByRole("button", { name: /生成する/ });
  await expectTapSize(submit);
  // 「生成」ボタンはスクロールしなくても見えている（6.5 節）
  const submitBox = (await submit.boundingBox())!;
  expect(submitBox.y + submitBox.height).toBeLessThanOrEqual(barBox.y + 1);

  // 条件はボトムシート。上の暗い部分のタップ・「閉じる」・「決定」のどれでも閉じる
  const conditions = page.getByRole("button", { name: /^条件/ });
  await expectTapSize(conditions);
  const sheet = page.getByRole("dialog", { name: "条件" });
  await conditions.tap();
  await expect(sheet).toBeVisible();
  await page.touchscreen.tap(195, 20);
  await expect(sheet).toBeHidden();
  await conditions.tap();
  await expect(sheet).toBeVisible();
  await expectTapSize(sheet.getByRole("button", { name: "閉じる" }));
  await sheet.getByRole("button", { name: "閉じる" }).tap();
  await expect(sheet).toBeHidden();
  await conditions.tap();
  await expect(sheet).toBeVisible();
  const two = sheet.getByRole("group", { name: "枚数" }).getByRole("button", { name: "2" });
  await expectTapSize(two);
  await two.tap();
  await expect(two).toHaveAttribute("aria-pressed", "true");
  await expectMinimumTargets(page);
  await shot(page, "options-sheet");
  const ok = sheet.getByRole("button", { name: "決定" });
  await expectTapSize(ok);
  await ok.tap();
  await expect(sheet).toBeHidden();
  await expect(conditions).toContainText("2 枚");

  await expectMinimumTargets(page);
  await submit.tap();
  const results = page.getByTestId("result-image");
  await expect(results).toHaveCount(2, { timeout: 60_000 });
  // 結果は 2 列（6.5 節）
  const [a, b] = [(await results.nth(0).boundingBox())!, (await results.nth(1).boundingBox())!];
  expect(Math.abs(a.y - b.y)).toBeLessThan(2);
  expect(b.x).toBeGreaterThan(a.x);
  await expectMinimumTargets(page);
  await shot(page, "generate-done");

  // 拡大した結果は「‹ ›」で前後の画像へ移る
  await results.nth(0).getByRole("button").tap();
  const viewer = page.getByRole("dialog", { name: /^結果/ });
  await expect(viewer).toBeVisible();
  await expect(viewer.getByRole("heading")).toHaveText("結果 01");
  await expect(viewer.getByText("1 / 2")).toBeVisible();
  await expectSidesBeside(viewer, viewer.getByRole("img"));
  await expect(viewer.getByRole("button", { name: "前の画像" })).toBeDisabled();
  await expectTapSize(viewer.getByRole("button", { name: "次の画像" }));
  await viewer.getByRole("button", { name: "次の画像" }).tap();
  await expect(viewer.getByRole("heading")).toHaveText("結果 02");
  await expect(viewer.getByRole("button", { name: "次の画像" })).toBeDisabled();
  await viewer.getByRole("button", { name: "前の画像" }).tap();
  await expect(viewer.getByRole("heading")).toHaveText("結果 01");
  // 全画面（#72）: 画面いっぱいに出し、左右の「‹ ›」で移り、閉じると拡大に戻る
  await viewer.getByRole("button", { name: "全画面" }).tap();
  const full = page.locator("[data-testid=fullscreen][open]");
  await expect(full).toBeVisible();
  await expect(full.getByText("1 / 2")).toBeVisible();
  const fullImg = (await full.getByRole("img").boundingBox())!;
  expect(fullImg.height, "画像が画面の高さの半分以上").toBeGreaterThan(844 / 2);
  await expectSidesBeside(full, full.getByRole("img"));
  await expectMinimumTargets(page);
  await shot(page, "fullscreen");
  await full.getByRole("button", { name: "次の画像" }).tap();
  await expect(full.getByText("2 / 2")).toBeVisible();
  await full.getByRole("button", { name: "閉じる" }).tap();
  await expect(full).toBeHidden();
  await expect(viewer.getByRole("heading")).toHaveText("結果 02");
  await viewer.getByRole("button", { name: "閉じる" }).tap();
  await expect(viewer).toBeHidden();


  // ── ジョブ ──
  await tabs.getByRole("link", { name: "ジョブ" }).tap();
  await expect(page).toHaveURL(/\/jobs$/);
  await expect(tabs.getByRole("link", { name: "ジョブ" })).toHaveAttribute("aria-current", "page");
  const item = page.getByTestId("job-item").first();
  await expect(item).toHaveAttribute("data-status", "done");
  await expect(item).toContainText("生成 · 2 枚");
  const view = item.getByRole("link", { name: "見る" });
  await expectTapSize(view);
  await expectMinimumTargets(page);
  await shot(page, "jobs");

  // ── ライブラリ ──
  await tabs.getByRole("link", { name: "ライブラリ" }).tap();
  await expect(page).toHaveURL(/\/library/);
  const thumbs = page.getByTestId("library-item");
  await expect(thumbs.first()).toBeVisible();
  await expectTapSize(thumbs.first());
  await expectMinimumTargets(page);
  await shot(page, "library");
  await thumbs.first().tap();
  const detail = page.getByRole("dialog", { name: "画像の詳細" });
  await expect(detail).toBeVisible();
  await expect(detail).toContainText("e2e mobile");
  await expectMinimumTargets(page);
  await shot(page, "library-detail");
  // 詳細から前後の画像へ
  const count = await thumbs.count();
  await expect(detail.getByText(`1 / ${count}`)).toBeVisible();
  await expectSidesBeside(detail, detail.getByRole("link", { name: "元の大きさで開く" }));
  await detail.getByRole("button", { name: "次の画像" }).tap();
  await expect(detail.getByText(`2 / ${count}`)).toBeVisible();
  await expect(page).toHaveURL(new RegExp(`image=${await thumbs.nth(1).getAttribute("data-image-id")}`));
  await detail.getByRole("button", { name: "前の画像" }).tap();
  await expect(detail.getByText(`1 / ${count}`)).toBeVisible();
  // 詳細から全画面へ。一覧の中で移り、閉じると最後に見た画像の詳細になる
  await detail.getByRole("button", { name: "全画面で見る" }).tap();
  const libFull = page.locator("[data-testid=fullscreen][open]");
  await expect(libFull.getByText(`1 / ${count}`)).toBeVisible();
  await libFull.getByRole("button", { name: "次の画像" }).tap();
  await expect(libFull.getByText(`2 / ${count}`)).toBeVisible();
  await page.keyboard.press("Escape");
  await expect(libFull).toBeHidden();
  await expect(detail.getByText(`2 / ${count}`)).toBeVisible();
  await detail.getByRole("button", { name: "前の画像" }).tap();
  await expect(detail.getByText(`1 / ${count}`)).toBeVisible();
  await page.keyboard.press("Escape");
  await expect(detail).toBeHidden();

  // ── アカウント ──
  await tabs.getByRole("link", { name: "アカウント" }).tap();
  await expect(page).toHaveURL(/\/account$/);
  const usage = page.getByRole("region", { name: "使用量" });
  await expect(usage).toBeVisible();
  // 生成した 2 枚が今日・今週に足されている（上限は既定で無い）
  await expect(usage.getByRole("definition").nth(0)).toHaveText(`${before.usage.today + 2} / 上限なし`);
  await expect(usage.getByRole("definition").nth(1)).toHaveText(`${before.usage.week + 2} / 上限なし`);
  for (const name of [/^設定/, /^管理/]) await expectTapSize(page.getByRole("link", { name }));
  await expectTapSize(page.getByRole("button", { name: "ログアウト" }));
  await expectMinimumTargets(page);
  await shot(page, "account");

  // ── 画面の外で終わったジョブの知らせ（5.2 節）: ライブラリにいる間に 1 枚生成が終わる ──
  await tabs.getByRole("link", { name: "ライブラリ" }).tap();
  await expect(page).toHaveURL(/\/library/);
  // SSE の接続を待ってから送る（待ち → 完了 の変化を画面が受け取れるように）
  await page.waitForLoadState("networkidle");
  const res = await page.request.post("/api/jobs/generate", {
    multipart: { prompt: "e2e mobile: notice", size: "512x512", n: "1" },
    headers: { Origin: new URL(page.url()).origin },
  });
  expect(res.status()).toBe(201);
  const toast = page.getByRole("status").filter({ hasText: "が終わりました" });
  await expect(toast).toBeVisible({ timeout: 60_000 });
  await expectTapSize(toast.getByRole("link", { name: "結果を見る" }));
  const jobsTab = tabs.getByRole("link", { name: /ジョブ/ });
  await expect(jobsTab).toContainText("1 件の新しい結果");
  await shot(page, "job-notice");
  // 数秒で消える（完了の知らせは控えめに）
  await expect(toast).toBeHidden({ timeout: 10_000 });
  await jobsTab.tap();
  await expect(page).toHaveURL(/\/jobs$/);
  await expect(jobsTab).not.toContainText("新しい結果");
});
