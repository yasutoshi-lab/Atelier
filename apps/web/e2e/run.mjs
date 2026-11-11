#!/usr/bin/env node
// e2e の前に起こすものを起こし、Playwright を流し、終わったら止める（Node 標準モジュールだけ）。
//
//   pnpm --dir apps/web test:e2e                 # auth.spec.ts
//   pnpm --dir apps/web test:e2e -- --grep 撮影  # 画面の撮影（E2E_SCREENSHOTS=1 を付ける）
//   E2E_KEEP=1 pnpm --dir apps/web test:e2e      # 終わっても止めない（Ctrl+C で止める）
//
// 起こすもの（ポートは環境変数で変えられる）:
//   db           docker compose -p atelier-e2e-auth --profile db up -d --wait db（DB_PORT=55433）。
//                ほかの作業の db と取り違えないよう、compose のプロジェクト名を分けている。
//                流す前に alembic で空にする（downgrade base → upgrade head）
//   モック GitHub  apps/api/tests/mock_github.py（127.0.0.1:8201）
//   Backend      uvicorn app.main:app（127.0.0.1:8101）。GitHub はモックへ、ALLOWED_ORIGINS は画面
//   画面          next dev（localhost:3101。API_ORIGIN=http://127.0.0.1:8101）
// どれかのポートが埋まっていれば中断する（ほかのサーバーを引き継がない・止めない）。

import { spawn, spawnSync } from "node:child_process";
import { randomBytes } from "node:crypto";
import { createConnection } from "node:net";
import { dirname, join } from "node:path";
import { fileURLToPath } from "node:url";

const WEB = dirname(dirname(fileURLToPath(import.meta.url)));
const ROOT = join(WEB, "..", "..");
const API = join(ROOT, "apps", "api");

const WEB_PORT = Number(process.env.E2E_WEB_PORT ?? 3101);
const API_PORT = Number(process.env.E2E_API_PORT ?? 8101);
const GH_PORT = Number(process.env.E2E_GITHUB_PORT ?? 8201);
const DB_PORT = Number(process.env.E2E_DB_PORT ?? 55433);
const COMPOSE_PROJECT = process.env.E2E_COMPOSE_PROJECT ?? "atelier-e2e-auth";
const ADMIN_LOGIN = process.env.E2E_ADMIN_LOGIN ?? "e2e-admin";

const BASE_URL = `http://localhost:${WEB_PORT}`;
const API_ORIGIN = `http://127.0.0.1:${API_PORT}`;
const GITHUB_URL = `http://127.0.0.1:${GH_PORT}`;
const args = process.argv.slice(2).filter((a) => a !== "--");
// spec を指定しなければ、認証の spec だけを流す（generate.spec.ts は e2e/run-generate.mjs が別の環境で流す）
if (!args.some((a) => a.includes(".spec."))) args.unshift("e2e/auth.spec.ts", "e2e/screens.spec.ts");
const screenshots = args.some((a) => /撮影/.test(a));

const env = {
  ...process.env,
  DB_PORT: String(DB_PORT),
  DATABASE_URL: `postgresql+psycopg://atelier:atelier@127.0.0.1:${DB_PORT}/atelier`,
  SESSION_SECRET: randomBytes(32).toString("hex"),
  ALLOWED_ORIGINS: BASE_URL,
  GITHUB_CLIENT_ID: "mock-client",
  GITHUB_CLIENT_SECRET: "mock-secret",
  GITHUB_OAUTH_URL: GITHUB_URL,
  GITHUB_API_URL: GITHUB_URL,
  GITHUB_REDIRECT_URL: `${BASE_URL}/api/auth/github/callback`,
  GITHUB_ORG: "",
  ADMIN_GITHUB_LOGIN: ADMIN_LOGIN,
  MAIL_PROVIDER: "none",
  MOCK_GITHUB_USER: ADMIN_LOGIN,
  API_ORIGIN,
  E2E_BASE_URL: BASE_URL,
  // 開発用ボタン（N）を出さない（next.config.ts の devIndicators）
  E2E_NEXT_DEV: "1",
  E2E_MOCK_GITHUB_URL: GITHUB_URL,
  E2E_ADMIN_LOGIN: ADMIN_LOGIN,
  NEXT_TELEMETRY_DISABLED: "1",
  PLAYWRIGHT_SKIP_BROWSER_DOWNLOAD: "1",
  ...(screenshots ? { E2E_SCREENSHOTS: "1" } : {}),
};

const children = [];
let dbStarted = false;

function log(msg) {
  console.log(`[e2e] ${msg}`);
}

function portInUse(port) {
  return new Promise((resolve) => {
    const s = createConnection({ port, host: "127.0.0.1" });
    s.once("connect", () => (s.destroy(), resolve(true)));
    s.once("error", () => resolve(false));
  });
}

function runSync(cmd, argv, opts = {}) {
  log(`$ ${cmd} ${argv.join(" ")}`);
  const r = spawnSync(cmd, argv, { stdio: "inherit", env, ...opts });
  if (r.status !== 0) throw new Error(`${cmd} が失敗しました（${r.status}）`);
}

function start(name, cmd, argv, opts = {}) {
  log(`起動 ${name}: ${cmd} ${argv.join(" ")}`);
  const child = spawn(cmd, argv, { env, detached: true, stdio: ["ignore", "pipe", "pipe"], ...opts });
  const prefix = (chunk) =>
    String(chunk)
      .split("\n")
      .filter(Boolean)
      .forEach((l) => process.env.E2E_VERBOSE && console.log(`[${name}] ${l}`));
  child.stdout.on("data", prefix);
  child.stderr.on("data", (c) => {
    prefix(c);
    if (!process.env.E2E_VERBOSE && /error|Traceback/i.test(String(c))) process.stderr.write(`[${name}] ${c}`);
  });
  child.on("exit", (code) => code && log(`${name} が終了しました（${code}）`));
  children.push({ name, child });
  return child;
}

async function waitHttp(name, url, timeoutMs = 120_000) {
  const until = Date.now() + timeoutMs;
  while (Date.now() < until) {
    try {
      const res = await fetch(url, { redirect: "manual" });
      if (res.status < 500) return log(`${name} 準備できました（${url}）`);
    } catch {
      // まだ起きていない
    }
    await new Promise((r) => setTimeout(r, 500));
  }
  throw new Error(`${name} が ${timeoutMs / 1000} 秒で起きませんでした（${url}）`);
}

function stopAll() {
  for (const { name, child } of children.reverse()) {
    if (child.exitCode !== null) continue;
    try {
      process.kill(-child.pid, "SIGTERM");
      log(`停止 ${name}`);
    } catch {
      // もう止まっている
    }
  }
  if (dbStarted) {
    spawnSync("docker", ["compose", "-p", COMPOSE_PROJECT, "--profile", "db", "stop", "db"], {
      cwd: ROOT,
      env,
      stdio: "inherit",
    });
    log("db を止めました");
  }
}

let stopping = false;
function onSignal() {
  if (stopping) return;
  stopping = true;
  stopAll();
  process.exit(130);
}
process.on("SIGINT", onSignal);
process.on("SIGTERM", onSignal);

async function main() {
  for (const [name, port] of [
    ["画面", WEB_PORT],
    ["Backend", API_PORT],
    ["モック GitHub", GH_PORT],
    ["db", DB_PORT],
  ]) {
    if (await portInUse(port)) throw new Error(`${name} のポート ${port} は使用中です。止めてから流してください`);
  }

  runSync("docker", ["compose", "-p", COMPOSE_PROJECT, "--profile", "db", "up", "-d", "--wait", "db"], { cwd: ROOT });
  dbStarted = true;
  // 毎回空の DB から（最初の管理者の初回登録から始めるため）
  runSync("uv", ["--directory", API, "run", "alembic", "downgrade", "base"]);
  runSync("uv", ["--directory", API, "run", "alembic", "upgrade", "head"]);

  start("github", "uv", ["--directory", API, "run", "python", "-m", "tests.mock_github", "--port", String(GH_PORT)]);
  start("api", "uv", [
    "--directory", API, "run", "uvicorn", "app.main:app", "--host", "127.0.0.1", "--port", String(API_PORT),
  ]);
  start("web", "pnpm", ["--dir", WEB, "exec", "next", "dev", "--port", String(WEB_PORT)]);

  await waitHttp("モック GitHub", `${GITHUB_URL}/_mock/config`);
  await waitHttp("Backend", `${API_ORIGIN}/api/health`);
  await waitHttp("画面", `${BASE_URL}/login`, 180_000);
  // 最初の表示で各画面をコンパイルしておく（テストの待ちを短くする）
  for (const p of ["/login", "/signup", "/account", "/admin", "/jobs", "/"]) {
    await fetch(`${BASE_URL}${p}`, { redirect: "manual" }).catch(() => {});
  }

  const r = spawnSync("pnpm", ["--dir", WEB, "exec", "playwright", "test", ...args], { stdio: "inherit", env });
  if (process.env.E2E_KEEP) {
    log(`起こしたままにしています（${BASE_URL}）。Ctrl+C で止めます`);
    await new Promise(() => {});
  }
  return r.status ?? 1;
}

main()
  .then((code) => {
    stopAll();
    process.exit(code);
  })
  .catch((err) => {
    console.error(`[e2e] ${err.message}`);
    stopAll();
    process.exit(1);
  });
