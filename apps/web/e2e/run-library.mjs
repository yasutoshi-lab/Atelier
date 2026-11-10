#!/usr/bin/env node
// e2e「ライブラリ → 生成・編集・説明」（e2e/library.spec.ts。実装計画 Phase 4 の完了条件）を流す。
// 起こすもの・止め方は run-generate.mjs と同じ（db・モック vLLM・Backend・next dev）。ここでは流す spec と、
// ほかの担当と重ならない既定のポート・compose のプロジェクト名・モックの待ち時間だけを変える。
//
//   node apps/web/e2e/run-library.mjs
//   E2E_SCREENSHOTS=/tmp/shots node apps/web/e2e/run-library.mjs    # PC 1440・モバイル 390 の画面も撮る
//
// 既定のポート: next dev 3103・Backend 8103・モック vLLM 8198・db 55435（プロジェクト atelier-web-e2e-p4）。
// どれも E2E_WEB_PORT・E2E_API_PORT・E2E_VLLM_PORT・E2E_DB_PORT・E2E_COMPOSE_PROJECT で変えられる。

const env = process.env;
env.E2E_SPEC ??= "e2e/library.spec.ts";
env.E2E_WEB_PORT ??= "3103";
env.E2E_API_PORT ??= "8103";
env.E2E_VLLM_PORT ??= "8198";
env.E2E_DB_PORT ??= "55435";
env.E2E_COMPOSE_PROJECT ??= "atelier-web-e2e-p4";
env.MOCK_VLLM_DELAY ??= "1";
env.E2E_LOGIN ??= "e2e-library";

await import("./run-generate.mjs");
