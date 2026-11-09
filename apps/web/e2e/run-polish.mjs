#!/usr/bin/env node
// e2e「モバイル 390×844 の流れ」（e2e/mobile.spec.ts）と「アクセシビリティ（axe）」（e2e/a11y.spec.ts）を流す
// （実装計画 Phase 6）。起こすもの・止め方は run-generate.mjs と同じ（db・モック vLLM・Backend・next dev）。
// 管理画面も調べるので、ログインする利用者は管理者（seed_session --role admin）にする。
//
//   node apps/web/e2e/run-polish.mjs
//   E2E_SPEC=e2e/a11y.spec.ts node apps/web/e2e/run-polish.mjs     # 片方だけ
//
// 既定のポート: next dev 3106・Backend 8106・モック vLLM 8196・db 55437（プロジェクト atelier-p6-e2e）。
// どれも E2E_WEB_PORT・E2E_API_PORT・E2E_VLLM_PORT・E2E_DB_PORT・E2E_COMPOSE_PROJECT で変えられる。

const env = process.env;
env.E2E_SPEC ??= "e2e/mobile.spec.ts e2e/a11y.spec.ts";
env.E2E_WEB_PORT ??= "3106";
env.E2E_API_PORT ??= "8106";
env.E2E_VLLM_PORT ??= "8196";
env.E2E_DB_PORT ??= "55437";
env.E2E_COMPOSE_PROJECT ??= "atelier-p6-e2e";
env.MOCK_VLLM_DELAY ??= "1";
env.E2E_LOGIN ??= "e2e-polish";
env.E2E_ROLE ??= "admin";

await import("./run-generate.mjs");
