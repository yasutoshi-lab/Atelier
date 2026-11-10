// アクセシビリティ（axe-core）: 主要な画面で WCAG 2.2 AA 相当のルールの違反が 0 件（実装計画 Phase 6、
// ui-requirements 6.3 節）。PC（1440×900）とモバイル（390×844）の両方で調べる。
// 起こし方は e2e/run-polish.mjs（ログインは tests/seed_session.py の Cookie。管理画面のため管理者）。
//
// 調べるのは axe の自動判定できるルールだけ（キーボードだけで操作できるか・読み上げの順番などは手で確かめる）。

import AxeBuilder from "@axe-core/playwright";
import { expect, test, type Page } from "@playwright/test";

const SESSION = process.env.E2E_SESSION ?? "";
const ORIGIN = new URL(process.env.E2E_BASE_URL ?? "http://localhost:3106").origin;

test.skip(!SESSION, "E2E_SESSION（tests.seed_session の出力）が要る。node e2e/run-polish.mjs から流す");

// WCAG 2.0・2.1・2.2 の A と AA
const TAGS = ["wcag2a", "wcag2aa", "wcag21a", "wcag21aa", "wcag22a", "wcag22aa"];

type Screen = {
  name: string;
  path: string | ((imageId: string) => string);
  /** 開いたあと、調べる前に待つもの */
  ready: (page: Page) => Promise<void>;
  login?: boolean;
};

const main = (page: Page) => page.locator("main, [role=main]").first();

const SCREENS: Screen[] = [
  {
    name: "ログイン",
    path: "/login",
    login: false,
    ready: async (page) => {
      await expect(page.getByRole("button", { name: "GitHub で続ける" })).toBeVisible();
    },
  },
  {
    name: "パスワードを忘れた",
    path: "/password/forgot",
    login: false,
    ready: async (page) => {
      await expect(page.getByRole("button").first()).toBeVisible();
    },
  },
  {
    name: "生成",
    path: "/",
    ready: async (page) => {
      await expect(page.getByRole("textbox", { name: "プロンプト" })).toBeVisible();
      await expect(page.getByTestId("server-status").locator("visible=true").first()).toContainText(/受付中|停止|読み込み/);
    },
  },
  {
    name: "生成（条件の詳細を開く）",
    path: "/",
    ready: async (page) => {
      // モバイルは条件のシートを開いてから
      if ((page.viewportSize()?.width ?? 1440) < 768) await page.getByRole("button", { name: /^条件/ }).click();
      await page.locator("summary").filter({ hasText: "詳細" }).locator("visible=true").first().click();
      await expect(page.getByLabel("幅").locator("visible=true").first()).toBeVisible();
      await expect(page.getByLabel("枚数（5 枚以上）").locator("visible=true").first()).toBeVisible();
    },
  },
  {
    name: "ジョブ",
    path: "/jobs",
    ready: async (page) => {
      await expect(page.getByText("自分のジョブ")).toBeVisible();
      await expect(page.locator("[data-job-id]").locator("visible=true").first()).toBeVisible();
    },
  },
  {
    name: "編集（画像なし）",
    path: "/edit",
    ready: async (page) => {
      await expect(main(page)).toBeVisible();
      await page.waitForLoadState("networkidle");
    },
  },
  {
    name: "編集",
    path: (id) => `/edit?image=${id}`,
    ready: async (page) => {
      await expect(page.getByTestId("mark-canvas").locator("visible=true").first()).toBeVisible();
      await page.waitForLoadState("networkidle");
    },
  },
  {
    name: "画像の説明",
    path: (id) => `/describe?image=${id}`,
    ready: async (page) => {
      await expect(main(page)).toBeVisible();
      await page.waitForLoadState("networkidle");
    },
  },
  {
    name: "ライブラリ",
    path: "/library",
    ready: async (page) => {
      await expect(page.getByTestId("library-item").first()).toBeVisible();
      await page.waitForLoadState("networkidle");
    },
  },
  {
    name: "ライブラリの詳細",
    path: (id) => `/library?image=${id}`,
    ready: async (page) => {
      await expect(page.getByTestId("library-detail").locator("visible=true").first()).toBeVisible();
      await page.waitForLoadState("networkidle");
    },
  },
  {
    name: "アカウント",
    path: "/account",
    ready: async (page) => {
      await expect(page.getByRole("region", { name: "使用量" })).toBeVisible();
      await expect(page.getByRole("region", { name: "セッション" })).toBeVisible();
      await page.waitForLoadState("networkidle");
    },
  },
  {
    name: "設定",
    path: "/settings",
    ready: async (page) => {
      await expect(main(page).getByRole("heading").first()).toBeVisible();
      await page.waitForLoadState("networkidle");
    },
  },
  {
    name: "管理",
    path: "/admin",
    ready: async (page) => {
      await expect(page.getByRole("table")).toBeVisible();
      await page.waitForLoadState("networkidle");
    },
  },
];

type JobJson = { id: string; status: string; images: Array<{ id: string }> };

let imageId = "";


test.beforeAll(async ({ playwright, baseURL }) => {
  // 編集・説明・ライブラリの詳細に使う画像を 1 枚作る
  const request = await playwright.request.newContext({
    baseURL,
    extraHTTPHeaders: { Origin: ORIGIN, Cookie: `atelier_session=${SESSION}` },
  });
  const res = await request.post("/api/jobs/generate", {
    multipart: { prompt: "e2e a11y: a lighthouse at dusk", prompt_ja: "夕暮れの灯台", size: "512x512", n: "1" },
  });
  expect(res.status()).toBe(201);
  const { job } = (await res.json()) as { job: JobJson };
  await expect
    .poll(async () => ((await (await request.get(`/api/jobs/${job.id}`)).json()) as JobJson).status, { timeout: 60_000 })
    .toBe("done");
  imageId = ((await (await request.get(`/api/jobs/${job.id}`)).json()) as JobJson).images[0].id;
  await request.dispose();
});

for (const [device, viewport] of [
  ["PC", { width: 1440, height: 900 }],
  ["モバイル", { width: 390, height: 844 }],
] as const) {
  for (const screen of SCREENS) {
    test(`axe: ${screen.name}（${device}）`, async ({ browser, baseURL }) => {
      const mobile = viewport.width < 768;
      const context = await browser.newContext({ viewport, isMobile: mobile, hasTouch: mobile, locale: "ja-JP" });
      if (screen.login !== false) {
        await context.addCookies([
          { name: "atelier_session", value: SESSION, url: baseURL!, httpOnly: true, sameSite: "Lax" },
        ]);
      }
      const page = await context.newPage();
      await page.goto(typeof screen.path === "string" ? screen.path : screen.path(imageId));
      await screen.ready(page);
      // 表示の切り替えのアニメーション（色の途中の値でコントラストを測らないように）
      await page.waitForTimeout(400);

      const results = await new AxeBuilder({ page }).withTags(TAGS).analyze();
      // 調べた（通った）ルールがあること（読み込み前の空の画面を調べていないこと）
      expect(results.passes.length).toBeGreaterThan(10);
      const summary = results.violations.map((v) => ({
        id: v.id,
        impact: v.impact,
        help: v.help,
        nodes: v.nodes.slice(0, 5).map((n) => `${n.target.join(" ")} — ${n.failureSummary?.split("\n").slice(1).join(" ")}`),
      }));
      expect(summary, `${screen.name}（${device}）の axe の違反`).toEqual([]);
      await context.close();
    });
  }
}
