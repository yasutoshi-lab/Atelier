// ライブラリから「この条件で生成画面を開く」「編集」「説明文」が通る（実装計画 Phase 4 の完了条件）。
// 起こし方は e2e/run-library.mjs（モック vLLM・Backend・next dev・db。ログインは tests/seed_session.py の Cookie）。
// E2E_SCREENSHOTS=<dir> なら編集・説明・ライブラリを PC 1440・モバイル 390 で撮る。

import { expect, test, type APIRequestContext, type BrowserContext, type Page } from "@playwright/test";

const SESSION = process.env.E2E_SESSION ?? "";
// モック vLLM（説明文の文と、途中の文を送る間隔を変える。run-generate.mjs が渡す）
const VLLM_URL = process.env.E2E_VLLM_URL ?? "";
const SHOTS = process.env.E2E_SCREENSHOTS ?? "";

test.skip(!SESSION, "E2E_SESSION（tests.seed_session の出力）が要る。node e2e/run-library.mjs から流す");

async function login(context: BrowserContext, baseURL: string) {
  await context.addCookies([{ name: "atelier_session", value: SESSION, url: baseURL, httpOnly: true, sameSite: "Lax" }]);
}

type JobJson = { id: string; status: string; images: Array<{ id: string }>; result: { text?: string } | null };

async function waitJob(request: APIRequestContext, id: string): Promise<JobJson> {
  let job: JobJson | null = null;
  await expect
    .poll(
      async () => {
        const res = await request.get(`/api/jobs/${id}`);
        job = (await res.json()) as JobJson;
        return job.status;
      },
      { timeout: 60_000 },
    )
    .toBe("done");
  return job!;
}

/** API で 1 枚生成しておく（ライブラリの元）。プロンプトは日本語の元つき */
async function generateOne(page: Page, prompt: string, promptJa: string): Promise<{ jobId: string; imageId: string }> {
  const res = await page.request.post("/api/jobs/generate", {
    multipart: { prompt, prompt_ja: promptJa, size: "896x1152", n: "1", seed: "418522073" },
    // Backend は送り元のオリジンを確かめる（app/core/csrf.py）
    headers: { Origin: new URL(process.env.E2E_BASE_URL ?? "http://localhost:3103").origin },
  });
  expect(res.status()).toBe(201);
  const { job } = (await res.json()) as { job: JobJson };
  const done = await waitJob(page.request, job.id);
  return { jobId: job.id, imageId: done.images[0].id };
}

/** キャンバスに円を描く（マウス） */
async function drawCircle(page: Page) {
  const canvas = page.getByTestId("mark-canvas");
  const box = (await canvas.locator("canvas").boundingBox())!;
  const cx = box.x + box.width / 2;
  const cy = box.y + box.height / 2;
  const r = Math.min(box.width, box.height) / 4;
  await page.mouse.move(cx + r, cy);
  await page.mouse.down();
  for (let i = 1; i <= 24; i++) {
    const a = (i / 24) * Math.PI * 2;
    await page.mouse.move(cx + r * Math.cos(a), cy + r * Math.sin(a));
  }
  await page.mouse.up();
}

test.describe.configure({ mode: "serial" });

test("ライブラリから生成画面・編集・説明文へ", async ({ page, context, baseURL }) => {
  await login(context, baseURL!);
  await page.setViewportSize({ width: 1440, height: 960 });
  const stamp = Date.now();
  const prompt = `e2e library: a rainy back alley ${stamp}`;
  const promptJa = `雨上がりの路地 ${stamp}`;
  const { jobId, imageId } = await generateOne(page, prompt, promptJa);

  // ── ライブラリ: 日本語で探して選ぶ ──
  await page.goto("/library");
  const item = page.locator(`[data-testid="library-item"][data-image-id="${imageId}"]`);
  await expect(item).toBeVisible();
  await page.getByRole("searchbox", { name: /プロンプトで探す/ }).fill(`雨上がりの路地 ${stamp}`);
  await expect(page).toHaveURL(/q=/);
  await expect(page.getByTestId("library-item")).toHaveCount(1);
  await item.click();
  const detail = page.getByTestId("library-detail");
  await expect(detail).toHaveAttribute("data-image-id", imageId);
  await expect(detail).toContainText(promptJa);
  await expect(detail).toContainText(prompt);
  await expect(detail).toContainText("418522073");

  // お気に入り → 絞り込みに出る
  await detail.getByRole("button", { name: "お気に入り" }).click();
  await expect(detail.getByRole("button", { name: "お気に入り" })).toHaveAttribute("aria-pressed", "true");
  await page.locator("header").getByRole("button", { name: "お気に入り", exact: true }).click();
  await expect(page).toHaveURL(/favorite=1/);
  await expect(item).toBeVisible();

  if (SHOTS) await page.screenshot({ path: `${SHOTS}/pc-library.png` });

  // ── 「この条件で生成画面を開く」 → 生成画面に条件が入る ──
  await detail.getByRole("link", { name: "この条件で生成画面を開く" }).click();
  await expect(page).toHaveURL((u) => u.pathname === "/");
  await expect(page.getByRole("textbox", { name: "プロンプト" })).toHaveValue(prompt);
  // ?from= は読み終えたら外れる
  await expect(page).toHaveURL((u) => !u.search.includes("from="));
  expect(jobId).toBeTruthy();

  // ── 「編集」 → 印を描いて送る ──
  await page.goto(`/library?image=${imageId}`);
  await page.getByTestId("library-detail").getByRole("link", { name: "編集", exact: true }).click();
  await expect(page).toHaveURL(new RegExp(`/edit\\?image=${imageId}`));
  await expect(page.getByTestId("mark-canvas").locator("img")).toBeVisible();

  const instruction = page.getByRole("textbox", { name: "指示" });
  await page.getByRole("button", { name: "印で囲んだ場所" }).click();
  await instruction.fill("Change the umbrella to a red umbrella.");
  // 印を描かずに送ると、欄のそばに出る
  await page.getByRole("button", { name: /^編集する/ }).click();
  await expect(page.getByText("編集したい場所を、画像の上に赤い印で囲んでください。")).toBeVisible();
  // circled が無いと注意。送るプロンプトには定型文
  await expect(page.getByTestId("mark-hint")).toBeVisible();
  await instruction.fill("Change the circled umbrella to a red umbrella.");
  await expect(page.getByTestId("mark-hint")).toHaveCount(0);
  await expect(page.getByTestId("send-prompt")).toContainText("Remove the red circle. Keep everything else unchanged.");

  await drawCircle(page);
  if (SHOTS) await page.screenshot({ path: `${SHOTS}/pc-edit.png` });

  const editReq = page.waitForResponse((r) => r.url().endsWith("/api/jobs/edit") && r.request().method() === "POST");
  await page.getByRole("button", { name: /^編集する/ }).click();
  const editRes = await editReq;
  expect(editRes.status()).toBe(201);
  const edited = (await editRes.json()) as { job: JobJson & { mark_image_id?: string; params: { prompt: string } } };
  expect(edited.job.params.prompt).toBe("Change the circled umbrella to a red umbrella. Remove the red circle. Keep everything else unchanged.");
  expect(edited.job.mark_image_id).toBeTruthy();

  // 結果: 元画像と並べて出し、系譜は 生成 → 編集 1
  await expect(page.getByTestId("edit-result")).toBeVisible({ timeout: 60_000 });
  await expect(page.getByRole("button", { name: "同じ指示でもう一度" })).toBeVisible();
  await expect(page.getByTestId("lineage-item")).toHaveCount(2);
  await page.getByRole("button", { name: "印を見せる" }).click();
  await expect(page.getByTestId("mark-overlay")).toBeVisible();
  if (SHOTS) await page.screenshot({ path: `${SHOTS}/pc-edit-result.png` });
  const resultJob = await waitJob(page.request, edited.job.id);
  const editedId = resultJob.images[0].id;

  // ライブラリで編集の結果を開くと、元画像（系譜）が辿れる
  await page.getByRole("link", { name: "ライブラリで開く" }).click();
  await expect(page.getByTestId("library-detail")).toHaveAttribute("data-image-id", editedId);
  await expect(page.getByTestId("library-detail")).toContainText("印で囲んだ場所");
  await page.getByTestId("library-detail").getByRole("button", { name: /生成 ·/ }).first().click();
  await expect(page.getByTestId("library-detail")).toHaveAttribute("data-image-id", imageId);

  // ── 「説明文」 → 説明文を作る ──
  await page.getByTestId("library-detail").getByRole("link", { name: "説明文", exact: true }).click();
  await expect(page).toHaveURL((u) => u.pathname === "/describe");
  await expect(page.getByRole("img", { name: "画像 1", exact: true })).toBeVisible();
  await page.getByRole("button", { name: "一文で要約する" }).click();
  await expect(page.getByRole("textbox", { name: "指示" })).toHaveValue("この画像を一文で要約してください。");
  // 書いた分から順に出る（モックは 1 語ずつ 0.3 秒おきに送る）
  const sentence = "a quiet harbor at dawn with fishing boats and gulls";
  if (VLLM_URL) {
    await page.request.post(`${VLLM_URL}/_mock/config`, { data: { describe_text: sentence, stream_step: 0.3 } });
  }
  await page.getByRole("button", { name: /^説明文を作る/ }).click();
  if (VLLM_URL) {
    const partial = page.getByTestId("describe-partial");
    await expect(partial).toContainText("a quiet", { timeout: 60_000 });
    await expect(partial).not.toContainText("gulls");
    if (SHOTS) await page.screenshot({ path: `${SHOTS}/pc-describe-streaming.png` });
    // 書いている途中は直せない
    await expect(page.getByRole("button", { name: "直す" })).toHaveCount(0);
  }
  const text = page.getByTestId("describe-text");
  await expect(text).toContainText(VLLM_URL ? sentence : "mock description of 1 image(s)", { timeout: 60_000 });
  await expect(page.getByRole("button", { name: "生成のプロンプトに入れる" })).toBeVisible();
  if (SHOTS) await page.screenshot({ path: `${SHOTS}/pc-describe.png` });

  // 書き終わったら直せる。やめると元のまま、保存すると書き換わる
  await page.getByRole("button", { name: "直す" }).click();
  const box = page.getByTestId("describe-edit");
  await box.fill("直す前に、やめる");
  await page.getByRole("button", { name: "やめる" }).click();
  await expect(text).not.toContainText("やめる");
  await page.getByRole("button", { name: "直す" }).click();
  await box.fill("夜明けの静かな港。漁船とカモメ。");
  if (SHOTS) await page.screenshot({ path: `${SHOTS}/pc-describe-edit.png` });
  await page.getByRole("button", { name: "保存" }).click();
  await expect(text).toHaveText("夜明けの静かな港。漁船とカモメ。");
  await expect(page.getByText("直した文です。")).toBeVisible();
  if (VLLM_URL) await page.request.post(`${VLLM_URL}/_mock/config`, { data: { describe_text: null, stream_step: 0.02 } });

  // 説明文は画像に紐づいて残る（直した文で）
  await page.goto(`/library?image=${imageId}`);
  await expect(page.getByTestId("library-detail")).toContainText("夜明けの静かな港。漁船とカモメ。");

  // ── 削除（確認つき） ──
  await page.goto(`/library?image=${editedId}`);
  await page.getByTestId("library-detail").getByRole("button", { name: "削除" }).click();
  await page.getByRole("dialog", { name: "この画像を削除しますか" }).getByRole("button", { name: "削除する" }).click();
  await expect(page.locator(`[data-testid="library-item"][data-image-id="${editedId}"]`)).toHaveCount(0);
  expect((await page.request.get(`/api/images/${editedId}`)).status()).toBe(404);
});

test("モバイル 390: ライブラリ・編集・説明", async ({ browser, baseURL }) => {
  const context = await browser.newContext({ viewport: { width: 390, height: 844 }, hasTouch: true, isMobile: true, deviceScaleFactor: 2 });
  await login(context, baseURL!);
  const page = await context.newPage();
  const stamp = Date.now();
  const { imageId } = await generateOne(page, `e2e mobile ${stamp}`, `モバイル ${stamp}`);

  await page.goto("/library");
  await expect(page.locator(`[data-testid="library-item"][data-image-id="${imageId}"]`)).toBeVisible();
  if (SHOTS) await page.screenshot({ path: `${SHOTS}/mobile-library.png` });
  await page.locator(`[data-testid="library-item"][data-image-id="${imageId}"]`).click();
  const detail = page.getByTestId("library-detail");
  await expect(detail).toBeVisible();
  if (SHOTS) await page.screenshot({ path: `${SHOTS}/mobile-library-detail.png` });
  await detail.getByRole("link", { name: "編集", exact: true }).click();
  await expect(page).toHaveURL(/\/edit\?image=/);
  await expect(page.getByTestId("mark-canvas").locator("img")).toBeVisible();
  if (SHOTS) await page.screenshot({ path: `${SHOTS}/mobile-edit.png` });

  await page.goto(`/describe?image=${imageId}`);
  await page.getByRole("button", { name: /^説明文を作る/ }).click();
  await expect(page.getByTestId("describe-text")).toBeVisible({ timeout: 60_000 });
  if (SHOTS) await page.screenshot({ path: `${SHOTS}/mobile-describe.png` });
  await context.close();
});

test("リクエストの履歴（新規・選び直し）とライブラリのフォルダ", async ({ page, context, baseURL }) => {
  await login(context, baseURL!);
  const stamp = Date.now();
  // 2 枚のリクエストを 1 つ、1 枚のリクエストを 1 つ作る
  const origin = new URL(process.env.E2E_BASE_URL ?? "http://localhost:3103").origin;
  const res = await page.request.post("/api/jobs/generate", {
    multipart: { prompt: `two kites ${stamp}`, prompt_ja: `凧が二つ ${stamp}`, size: "1024x1024", n: "2", seed: "7" },
    headers: { Origin: origin },
  });
  expect(res.status()).toBe(201);
  const two = (await res.json()) as { job: JobJson };
  await waitJob(page.request, two.job.id);
  const one = await generateOne(page, `one lantern ${stamp}`, `提灯がひとつ ${stamp}`);

  // ── 生成の画面: 履歴から選ぶと条件が戻り、結果が出る ──
  await page.goto("/");
  const prompt = page.getByRole("textbox", { name: "プロンプト" });
  await page.getByTestId("request-history").click();
  const history = page.getByRole("dialog", { name: "履歴" });
  await expect(history).toBeVisible();
  const item = history.locator(`[data-testid="history-item"][data-job-id="${two.job.id}"]`);
  await expect(item).toContainText(`凧が二つ ${stamp}`);
  await expect(item).toContainText("2 枚");
  if (SHOTS) await page.screenshot({ path: `${SHOTS}/pc-history.png` });
  await item.click();
  await expect(history).toBeHidden();
  await expect(prompt).toHaveValue(`two kites ${stamp}`);
  await expect(page.getByTestId("result-image")).toHaveCount(2);

  // 開き直すと、いま出しているリクエストに印が付く
  await page.getByTestId("request-history").click();
  await expect(history.locator(`[data-job-id="${two.job.id}"]`)).toHaveAttribute("aria-current", "true");
  await history.getByRole("button", { name: "閉じる" }).click();

  // 「＋ 新規」で欄と結果が空になる（前のリクエストは履歴に残る）
  await page.getByTestId("request-new").click();
  await expect(prompt).toHaveValue("");
  await expect(page.getByText("ここに結果が出ます")).toBeVisible();
  await page.reload();
  await expect(prompt).toHaveValue("");
  await page.getByTestId("request-history").click();
  await expect(history.locator(`[data-job-id="${two.job.id}"]`)).toBeVisible();
  await history.getByRole("button", { name: "閉じる" }).click();

  // ── 説明の画面: 新規と履歴 ──
  await page.goto(`/describe?image=${one.imageId}`);
  await page.getByRole("button", { name: /^説明文を作る/ }).click();
  await expect(page.getByTestId("describe-text")).toBeVisible({ timeout: 60_000 });
  await page.getByTestId("request-new").click();
  await expect(page.getByTestId("describe-text")).toHaveCount(0);
  await expect(page.getByText("ここに説明文が出ます")).toBeVisible();
  await page.getByTestId("request-history").click();
  await history.getByTestId("history-item").first().click();
  await expect(page.getByTestId("describe-text")).toBeVisible();

  // ── 編集の画面: 履歴から選ぶと元画像・指示が戻り、新規で空になる（前のテストの編集を使う） ──
  await page.goto("/edit");
  await page.getByTestId("request-history").click();
  await history.getByTestId("history-item").first().click();
  await expect(page).toHaveURL(/\/edit\?image=.+&job=/);
  await expect(page.getByRole("textbox", { name: "指示" })).not.toHaveValue("");
  await page.getByTestId("request-new").click();
  await expect(page).toHaveURL(/\/edit$/);
  await expect(page.getByRole("textbox", { name: "指示" })).toHaveValue("");

  // ── ライブラリ: リクエストの表示 → フォルダを開く → 一覧へ戻る ──
  await page.goto("/library");
  await page.getByRole("group", { name: "表示" }).getByRole("button", { name: "リクエスト" }).click();
  await expect(page).toHaveURL(/view=requests/);
  const folder = page.locator(`[data-testid="library-request"][data-job-id="${two.job.id}"]`);
  await expect(folder).toContainText(`凧が二つ ${stamp}`);
  await expect(folder).toContainText("生成 · 2 枚");
  await expect(folder.locator("img")).toHaveCount(2);
  await expect(page.locator(`[data-testid="library-request"][data-job-id="${one.jobId}"]`)).toContainText("1 枚");
  if (SHOTS) await page.screenshot({ path: `${SHOTS}/pc-library-requests.png` });
  await folder.click();
  await expect(page).toHaveURL(new RegExp(`job=${two.job.id}`));
  await expect(page.getByTestId("library-folder")).toHaveText(`凧が二つ ${stamp}`);
  await expect(page.getByTestId("library-item")).toHaveCount(2);
  await expect(page.getByTestId("library-detail")).toBeVisible();
  if (SHOTS) await page.screenshot({ path: `${SHOTS}/pc-library-folder.png` });
  await page.getByRole("button", { name: "← リクエスト一覧" }).click();
  await expect(folder).toBeVisible();
  // 画像の表示に戻すと、1 枚ずつの一覧
  await page.getByRole("group", { name: "表示" }).getByRole("button", { name: "画像" }).click();
  await expect(page).not.toHaveURL(/view=requests/);
  await expect(page.locator(`[data-testid="library-item"][data-image-id="${one.imageId}"]`)).toBeVisible();
});

test("削除: 生成の結果 1 枚・履歴のリクエスト・ライブラリのフォルダ（#70）", async ({ page, context, baseURL }) => {
  await login(context, baseURL!);
  const stamp = Date.now();
  const origin = new URL(process.env.E2E_BASE_URL ?? "http://localhost:3103").origin;
  const make = async (prompt: string, n: number) => {
    const res = await page.request.post("/api/jobs/generate", {
      multipart: { prompt, size: "1024x1024", n: String(n), seed: "11" },
      headers: { Origin: origin },
    });
    expect(res.status()).toBe(201);
    const job = ((await res.json()) as { job: JobJson }).job;
    await waitJob(page.request, job.id);
    return job.id;
  };
  const twoId = await make(`delete two ${stamp}`, 2);
  const histId = await make(`delete history ${stamp}`, 1);
  const folderId = await make(`delete folder ${stamp}`, 1);

  // ── 生成の結果を 1 枚だけ消す（拡大の「削除」） ──
  await page.goto(`/?job=${twoId}`);
  const results = page.getByTestId("result-image");
  await expect(results).toHaveCount(2);
  await results.first().getByRole("button").click();
  const viewer = page.getByRole("dialog", { name: /^結果/ });
  await viewer.getByRole("button", { name: "削除" }).click();
  const confirm = page.getByRole("dialog", { name: "この画像を削除しますか" });
  await expect(confirm).toContainText("元に戻せません");
  await confirm.getByTestId("confirm-delete").click();
  await expect(confirm).toBeHidden();
  // 拡大は残りの 1 枚に移り、結果は 1 枚になる
  await expect(viewer.getByText(/\d \/ \d/)).toHaveCount(0);
  await viewer.getByRole("button", { name: "閉じる" }).click();
  await expect(results).toHaveCount(1);
  const job = (await (await page.request.get(`/api/jobs/${twoId}`)).json()) as { images: { id: string }[] };
  expect(job.images).toHaveLength(1);

  // ── 履歴からリクエストを消す（いま出しているものなら新規に戻る） ──
  await page.getByTestId("request-history").click();
  const history = page.getByRole("dialog", { name: "履歴" });
  const row = history.locator(`[data-testid="history-item"][data-job-id="${histId}"]`);
  await expect(row).toBeVisible();
  await row.locator("xpath=..").getByTestId("history-delete").click();
  const confirmReq = page.getByRole("dialog", { name: "このリクエストを削除しますか" });
  await expect(confirmReq).toContainText("画像 1 枚");
  await confirmReq.getByTestId("confirm-delete").click();
  await expect(row).toHaveCount(0);
  expect((await page.request.get(`/api/jobs/${histId}`)).status()).toBe(404);
  // 表示中のリクエスト（twoId）を消すと「新規」に戻る
  const current = history.locator(`[data-testid="history-item"][data-job-id="${twoId}"]`);
  await current.locator("xpath=..").getByTestId("history-delete").click();
  await confirmReq.getByTestId("confirm-delete").click();
  await expect(current).toHaveCount(0);
  await history.getByRole("button", { name: "閉じる" }).click();
  await expect(page.getByRole("textbox", { name: "プロンプト" })).toHaveValue("");
  await expect(page.getByText("ここに結果が出ます")).toBeVisible();

  // ── ライブラリのフォルダからリクエストを消す ──
  await page.goto("/library?view=requests");
  const card = page.locator(`[data-testid="library-request"][data-job-id="${folderId}"]`);
  await expect(card).toBeVisible();
  await card.locator("xpath=..").getByTestId("library-request-delete").click();
  await page.getByRole("dialog", { name: "このリクエストを削除しますか" }).getByTestId("confirm-delete").click();
  await expect(card).toHaveCount(0);
  expect((await page.request.get(`/api/jobs/${folderId}`)).status()).toBe(404);
  await expect(page.locator(`[data-testid="library-request"][data-job-id="${twoId}"]`)).toHaveCount(0);
});
