// 生成 2 枚 → 進み具合が 1 枚ずつ進む → 結果が出る → ジョブ画面に done で出る（実装計画 Phase 3 の完了条件）。
// 起こし方は e2e/run-generate.mjs（モック vLLM は 1 枚ごとに MOCK_VLLM_DELAY 秒待つ）。
// ログインは Backend の tests/seed_session.py が出す Cookie の値（E2E_SESSION）を入れる。
// E2E_SCREENSHOTS=<dir> なら PC 1440・モバイル 390 の画面を撮る。

import { expect, test, type BrowserContext, type Page } from "@playwright/test";

const SESSION = process.env.E2E_SESSION ?? "";
const SHOTS = process.env.E2E_SCREENSHOTS ?? "";

async function login(context: BrowserContext, baseURL: string) {
  await context.addCookies([{ name: "atelier_session", value: SESSION, url: baseURL, httpOnly: true, sameSite: "Lax" }]);
}

async function currentJobId(page: Page): Promise<string> {
  return page.evaluate(() => JSON.parse(localStorage.getItem("atelier:generate:v1") ?? "{}").currentJobId as string);
}

test.skip(!SESSION, "E2E_SESSION（tests.seed_session の出力）が要る。node e2e/run-generate.mjs から流す");

test("生成 2 枚が 1 枚ずつ進み、結果とジョブ画面に出る", async ({ page, context, baseURL }) => {
  await login(context, baseURL!);

  const sse = page.waitForResponse((r) => r.url().includes("/api/jobs/events"));
  await page.goto("/");
  // SSE が中継を通ってつながる（切れていればポーリングに落ちるが、ここでは SSE を確かめる）
  const events = await sse;
  expect(events.status()).toBe(200);
  expect(events.headers()["content-type"]).toContain("text/event-stream");

  await expect(page.getByTestId("server-status").first()).toContainText("受付中");

  const prompt = page.getByRole("textbox", { name: "プロンプト" });
  await prompt.fill(`e2e: a rainy back alley after the rain ${Date.now()}`);
  await page.getByRole("group", { name: "枚数" }).getByRole("button", { name: "2" }).click();
  await page.getByRole("button", { name: /生成する/ }).click();

  const progress = page.getByTestId("job-progress");
  const results = page.getByTestId("result-image");

  // 1 枚目: 実行中で、まだ結果は無い
  await expect(progress).toHaveText("2 枚中 1 枚目", { timeout: 30_000 });
  await expect(results).toHaveCount(0);

  // 1 枚できると 2 枚目に進む（結果は 1 枚だけ）
  await expect(progress).toHaveText("2 枚中 2 枚目", { timeout: 30_000 });
  await expect(results).toHaveCount(1);

  if (SHOTS) {
    await page.screenshot({ path: `${SHOTS}/pc-generate-running.png`, fullPage: true });
  }

  // 2 枚目ができて完了
  await expect(results).toHaveCount(2, { timeout: 30_000 });
  await expect(progress).toHaveCount(0);
  await expect(page.getByRole("status").filter({ hasText: "完了" })).toBeVisible();

  // 縮小版が Backend から読める
  const imgs = results.locator("img");
  await expect(imgs.nth(1)).toHaveJSProperty("complete", true);
  for (const i of [0, 1]) {
    expect(await imgs.nth(i).evaluate((el: HTMLImageElement) => el.naturalWidth)).toBeGreaterThan(0);
  }
  // シードを出す
  await expect(results.first().locator("figcaption")).toHaveText(/^01 · \d+/);

  const jobId = await currentJobId(page);
  expect(jobId).toBeTruthy();

  // 再読み込みしても入力と結果が戻る
  await page.reload();
  await expect(prompt).toHaveValue(/e2e: a rainy back alley/);
  await expect(results).toHaveCount(2);

  // ジョブ画面に完了で出る
  await page.getByRole("navigation", { name: "メイン" }).first().getByRole("link", { name: "ジョブ" }).click();
  await expect(page).toHaveURL(/\/jobs$/);
  const row = page.locator(`tr[data-job-id="${jobId}"]`);
  await expect(row).toHaveAttribute("data-status", "done");
  await expect(row).toContainText("生成 · 2 枚");
  await expect(row).toContainText("完了");
  await expect(row.getByRole("link", { name: "結果を見る" })).toHaveAttribute("href", `/?job=${jobId}`);

  if (SHOTS) {
    await page.setViewportSize({ width: 1440, height: 900 });
    await page.screenshot({ path: `${SHOTS}/pc-jobs.png`, fullPage: true });
    await page.goto("/");
    await expect(results).toHaveCount(2);
    await page.screenshot({ path: `${SHOTS}/pc-generate-done.png`, fullPage: true });
  }
});

// スマートフォンでアプリを一度バックグラウンドにすると、SSE が切れたことに気づかないまま（onerror も来ない）
// 止まることがある。EventSource を包んで「黙って止まった」状態を作り、その間に終わったジョブが、
// 画面に戻ったとき（visibilitychange）に結果とライブラリへ出ることを確かめる（#145）
test("バックグラウンドの間に終わったジョブを、画面に戻ったら出す（#145）", async ({ page, context, baseURL }) => {
  await login(context, baseURL!);
  await page.addInitScript(() => {
    const Orig = window.EventSource;
    const all: Array<{ muted: boolean }> = [];
    // アプリは関数の listener だけを使う。黙らせた接続のイベントは捨てる
    function Muteable(url: string | URL, init?: EventSourceInit) {
      const es = new Orig(url, init);
      const state = { muted: false };
      all.push(state);
      const add = es.addEventListener.bind(es) as (type: string, fn: (ev: Event) => void) => void;
      (es as unknown as { addEventListener: unknown }).addEventListener = (type: string, fn: (ev: Event) => void) =>
        add(type, (ev) => {
          if (!state.muted) fn(ev);
        });
      return es;
    }
    window.EventSource = Muteable as unknown as typeof EventSource;
    (window as unknown as { __muteSse: () => void }).__muteSse = () => {
      for (const s of all) s.muted = true;
    };
  });

  // ライブラリを先に開いて、一覧を手元に持っておく（開き直しで読み直すことを確かめる）
  await page.goto("/library");
  const items = page.getByTestId("library-item");
  await page.waitForLoadState("networkidle");
  const before = await items.count();

  await page.getByRole("navigation", { name: "メイン" }).first().getByRole("link", { name: "生成" }).click();
  await expect(page).toHaveURL(/\/$/);
  await expect(page.getByTestId("server-status").first()).toContainText("受付中");
  await page.getByRole("textbox", { name: "プロンプト" }).fill(`e2e: resume after background ${Date.now()}`);
  await page.getByRole("group", { name: "枚数" }).getByRole("button", { name: "1" }).click();
  await page.getByRole("button", { name: /生成する/ }).click();
  const progress = page.getByTestId("job-progress");
  await expect(progress).toBeVisible({ timeout: 30_000 });
  const jobId = await currentJobId(page);

  // バックグラウンドに回した: SSE は黙って止まる
  await page.evaluate(() => (window as unknown as { __muteSse: () => void }).__muteSse());
  const status = async () => {
    const body = await (await page.request.get(`/api/jobs/${jobId}`)).json();
    return (body.job ?? body).status as string;
  };
  await expect.poll(status, { timeout: 60_000 }).toBe("done");
  // 戻る前は、まだ実行中のまま
  await expect(progress).toBeVisible();
  await expect(page.getByTestId("result-image")).toHaveCount(0);

  // 画面に戻った
  await page.evaluate(() => document.dispatchEvent(new Event("visibilitychange")));
  await expect(page.getByTestId("result-image")).toHaveCount(1, { timeout: 15_000 });
  await expect(progress).toHaveCount(0);

  // ライブラリを開き直すと、新しい画像が出る（再読み込みしない）
  await page.getByRole("navigation", { name: "メイン" }).first().getByRole("link", { name: "ライブラリ" }).click();
  await expect(page).toHaveURL(/\/library/);
  await expect(items).toHaveCount(before + 1, { timeout: 15_000 });
});

test("画面の撮影（PC 1440・モバイル 390）", async ({ browser, baseURL }) => {
  test.skip(!SHOTS, "E2E_SCREENSHOTS が無い");
  for (const [name, viewport, isMobile] of [
    ["pc", { width: 1440, height: 900 }, false],
    ["mobile", { width: 390, height: 844 }, true],
  ] as const) {
    const context = await browser.newContext({ viewport, isMobile, hasTouch: isMobile, deviceScaleFactor: 2 });
    await login(context, baseURL!);
    const page = await context.newPage();
    await page.goto("/");
    await page.getByRole("textbox", { name: "プロンプト" }).fill("雨上がりの路地裏。濡れた石畳にネオン看板が映り込み、傘をさした人が一人で歩いている。");
    if (isMobile) {
      await page.getByRole("button", { name: /^条件/ }).click();
      await page.getByRole("dialog").getByRole("button", { name: "2" }).click();
      await page.screenshot({ path: `${SHOTS}/${name}-options-sheet.png` });
      await page.getByRole("button", { name: "決定" }).click();
    } else {
      await page.getByRole("group", { name: "枚数" }).getByRole("button", { name: "2" }).click();
    }
    await page.getByRole("button", { name: /生成する/ }).click();
    await expect(page.getByTestId("job-progress")).toHaveText("2 枚中 2 枚目", { timeout: 30_000 });
    await page.screenshot({ path: `${SHOTS}/${name}-generate-running.png` });
    await expect(page.getByTestId("result-image")).toHaveCount(2, { timeout: 30_000 });
    await page.screenshot({ path: `${SHOTS}/${name}-generate-done.png` });
    await page.goto("/jobs");
    await expect(page.getByText("自分のジョブ")).toBeVisible();
    await page.screenshot({ path: `${SHOTS}/${name}-jobs.png`, fullPage: !isMobile });
    await context.close();
  }
});
