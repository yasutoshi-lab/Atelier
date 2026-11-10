// e2e（Playwright）。起こすもの（db・Backend・モック・next dev）は e2e/run.mjs（認証）と
// e2e/run-generate.mjs（生成 → ジョブ）がまとめて起こし、E2E_BASE_URL を渡す:
//   pnpm --dir apps/web test:e2e
// すでに起こしてあるなら、こちらだけでもよい:
//   E2E_BASE_URL=http://localhost:3101 pnpm --dir apps/web exec playwright test
// ブラウザは端末の Google Chrome（channel: "chrome"）。Playwright のブラウザはダウンロードしない。

import { defineConfig, devices } from "@playwright/test";

export const BASE_URL = process.env.E2E_BASE_URL ?? "http://localhost:3101";

export default defineConfig({
  testDir: "e2e",
  // 同じ DB を順に使う（初回登録 → 2 回目のログイン の順が要る）
  fullyParallel: false,
  workers: 1,
  retries: 0,
  timeout: 120_000,
  expect: { timeout: 15_000 },
  reporter: [["list"]],
  outputDir: "e2e/.results",
  use: {
    baseURL: BASE_URL,
    channel: "chrome",
    headless: true,
    locale: "ja-JP",
    timezoneId: "Asia/Tokyo",
    navigationTimeout: 60_000,
    trace: "retain-on-failure",
  },
  projects: [{ name: "chrome", use: { ...devices["Desktop Chrome"], channel: "chrome" } }],
});
