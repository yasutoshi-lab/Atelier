#!/usr/bin/env node
// e2e「生成 → ジョブ」（e2e/generate.spec.ts）を流す。Node の標準モジュールだけで、前に起こすものを
// 起こし、終わったら（失敗・Ctrl+C でも）止める。
//
//   node apps/web/e2e/run-generate.mjs                 # 起こして流して止める
//   node apps/web/e2e/run-generate.mjs -- --headed     # -- の後ろは playwright test に渡す
//   E2E_SCREENSHOTS=/tmp/shots node apps/web/e2e/run-generate.mjs   # 画面も撮る
//   E2E_VLLM_INFO_FILE=<server.json> …   # そのモデル（port はモックの 8199）が動いている扱いにする
//
// 起こすもの（ポートは環境変数で変えられる）:
//   db        docker compose --profile db（DB_PORT=55434。compose のプロジェクト名は E2E_COMPOSE_PROJECT、
//             既定 atelier-web-e2e。ほかの worktree・開発用の db とは別のコンテナ）。終わったら stop
//   モック vLLM apps/api/tests/mock_vllm.py（E2E_VLLM_PORT=8199、MOCK_VLLM_DELAY=6 秒／枚）
//   Backend   uvicorn（E2E_API_PORT=8102。VLLM_URL はモック、DATA_DIR は一時ディレクトリ）
//   next dev  （E2E_WEB_PORT=3102。API_ORIGIN は Backend）
// 8091（利用者の実機の vLLM）には向けない。使うポートが既にふさがっていれば、何も起こさずに止まる。

import { spawn, spawnSync } from "node:child_process";
import { mkdirSync, mkdtempSync, openSync, rmSync } from "node:fs";
import net from "node:net";
import { tmpdir } from "node:os";
import path from "node:path";
import { fileURLToPath } from "node:url";

const WEB_DIR = path.resolve(path.dirname(fileURLToPath(import.meta.url)), "..");
const ROOT = path.resolve(WEB_DIR, "../..");
const API_DIR = path.join(ROOT, "apps", "api");

const env = process.env;
const PORT = {
  web: Number(env.E2E_WEB_PORT ?? 3102),
  api: Number(env.E2E_API_PORT ?? 8102),
  vllm: Number(env.E2E_VLLM_PORT ?? 8199),
  db: Number(env.E2E_DB_PORT ?? env.DB_PORT ?? 55434),
};
const COMPOSE_PROJECT = env.E2E_COMPOSE_PROJECT ?? "atelier-web-e2e";
const DB_PASSWORD = env.DB_PASSWORD ?? "atelier";
const DATABASE_URL = `postgresql+psycopg://atelier:${DB_PASSWORD}@127.0.0.1:${PORT.db}/atelier`;
const WEB_ORIGIN = `http://localhost:${PORT.web}`;
const API_ORIGIN = `http://127.0.0.1:${PORT.api}`;
const VLLM_URL = `http://127.0.0.1:${PORT.vllm}`;
const DELAY = env.MOCK_VLLM_DELAY ?? "6";
const LOGIN = env.E2E_LOGIN ?? "e2e-user";
// 流す spec（run-library.mjs が e2e/library.spec.ts に変える）。空白で区切れば複数
const SPEC = env.E2E_SPEC ?? "e2e/generate.spec.ts";
const SPECS = SPEC.split(/\s+/).filter(Boolean);
// seed_session の役割（run-polish.mjs が管理画面を開くために admin にする）
const ROLE = env.E2E_ROLE ?? "";

if (PORT.vllm === 8091) {
  console.error("8091 は利用者の実機の vLLM。e2e のモックには別のポートを使ってください");
  process.exit(2);
}

const sep = process.argv.indexOf("--");
const playwrightArgs = sep >= 0 ? process.argv.slice(sep + 1) : [];

const work = mkdtempSync(path.join(tmpdir(), "atelier-e2e-"));
const logDir = path.join(work, "logs");
const dataDir = path.join(work, "data");
mkdirSync(logDir);
mkdirSync(dataDir);

const children = [];
let dbStarted = false;
let cleaning = false;

function log(msg) {
  console.log(`[e2e] ${msg}`);
}

function compose(args, extraEnv = {}) {
  return spawnSync("docker", ["compose", "-p", COMPOSE_PROJECT, "--profile", "db", ...args], {
    cwd: ROOT,
    env: { ...env, DB_PORT: String(PORT.db), DB_PASSWORD, ...extraEnv },
    stdio: "inherit",
  });
}

/** 背景で起こす（プロセスグループごと止められるように detached）。出力はログのファイルへ。 */
function start(name, cmd, args, { cwd, extraEnv }) {
  const out = openSync(path.join(logDir, `${name}.log`), "a");
  const child = spawn(cmd, args, {
    cwd,
    env: { ...env, ...extraEnv },
    stdio: ["ignore", out, out],
    detached: true,
  });
  child.name = name;
  children.push(child);
  child.on("exit", (code, signal) => {
    if (!cleaning) log(`${name} が止まりました（code=${code} signal=${signal}）。ログ: ${path.join(logDir, `${name}.log`)}`);
  });
  return child;
}

function portInUse(port) {
  return new Promise((resolve) => {
    const sock = net.connect({ port, host: "127.0.0.1" });
    sock.once("connect", () => {
      sock.destroy();
      resolve(true);
    });
    sock.once("error", () => resolve(false));
  });
}

async function waitFor(name, url, { timeoutMs = 120_000, ok = (r) => r.ok } = {}) {
  const until = Date.now() + timeoutMs;
  let last = "";
  while (Date.now() < until) {
    try {
      const res = await fetch(url, { redirect: "manual" });
      if (ok(res)) return;
      last = `HTTP ${res.status}`;
    } catch (e) {
      last = String(e?.cause?.code ?? e);
    }
    await new Promise((r) => setTimeout(r, 500));
  }
  throw new Error(`${name}（${url}）が起きませんでした（${last}）。ログ: ${logDir}`);
}

function run(cmd, args, { cwd, extraEnv, capture = false }) {
  const res = spawnSync(cmd, args, {
    cwd,
    env: { ...env, ...extraEnv },
    stdio: capture ? ["ignore", "pipe", "inherit"] : "inherit",
    encoding: "utf8",
  });
  if (res.status !== 0) throw new Error(`${cmd} ${args.join(" ")} が失敗しました（code=${res.status}）`);
  return capture ? res.stdout : "";
}

async function cleanup(keepTmp = false) {
  if (cleaning) return;
  cleaning = true;
  for (const child of children.reverse()) {
    if (child.exitCode == null && child.signalCode == null) {
      try {
        process.kill(-child.pid, "SIGTERM");
      } catch {
        // もう止まっている
      }
    }
  }
  // 止まるのを少し待ち、残っていれば強制で
  const until = Date.now() + 10_000;
  while (children.some((c) => c.exitCode == null && c.signalCode == null) && Date.now() < until) {
    await new Promise((r) => setTimeout(r, 200));
  }
  for (const child of children) {
    if (child.exitCode == null && child.signalCode == null) {
      try {
        process.kill(-child.pid, "SIGKILL");
      } catch {
        // もう止まっている
      }
    }
  }
  if (dbStarted && env.E2E_KEEP_DB !== "1") {
    log(`db を止めます（${COMPOSE_PROJECT}）`);
    compose(["stop", "db"]);
  }
  if (keepTmp || env.E2E_KEEP_TMP === "1") log(`一時ディレクトリ（ログ）を残しました: ${work}`);
  else rmSync(work, { recursive: true, force: true });
}

for (const sig of ["SIGINT", "SIGTERM"]) {
  process.on(sig, async () => {
    await cleanup();
    process.exit(130);
  });
}

async function main() {
  // 使うポートがふさがっていれば、ほかの人のサーバーを引き継がないよう止まる
  for (const [name, port] of Object.entries({ web: PORT.web, api: PORT.api, vllm: PORT.vllm })) {
    if (await portInUse(port)) {
      throw new Error(`${name} のポート ${port} が使われています。止めてから流すか、E2E_${name.toUpperCase()}_PORT で変えてください`);
    }
  }

  log(`db を起こします（127.0.0.1:${PORT.db}、プロジェクト ${COMPOSE_PROJECT}）`);
  dbStarted = true;
  if (compose(["up", "-d", "--wait", "db"]).status !== 0) throw new Error("db が起きませんでした");

  const apiEnv = {
    DATABASE_URL,
    SESSION_SECRET: env.SESSION_SECRET ?? "e2e-secret-0123456789abcdef0123456789abcdef",
    VLLM_URL,
    // E2E_VLLM_INFO_FILE で server.json を渡すと、そのモデルが動いている扱いになる（MiniMax-H3-Image の画面の確認など。#92）
    VLLM_INFO_FILE: env.E2E_VLLM_INFO_FILE ?? path.join(work, "none.json"),
    DATA_DIR: dataDir,
    ALLOWED_ORIGINS: WEB_ORIGIN,
    COOKIE_SECURE: "0",
  };

  log("マイグレーション");
  run("uv", ["--directory", API_DIR, "run", "alembic", "upgrade", "head"], { cwd: API_DIR, extraEnv: apiEnv });

  log(`モック vLLM を起こします（${VLLM_URL}、1 枚 ${DELAY} 秒）`);
  start("mock-vllm", "uv", ["--directory", API_DIR, "run", "python", "-m", "tests.mock_vllm", "--port", String(PORT.vllm)], {
    cwd: API_DIR,
    extraEnv: { MOCK_VLLM_DELAY: DELAY },
  });

  log(`Backend を起こします（${API_ORIGIN}）`);
  start(
    "api",
    "uv",
    ["--directory", API_DIR, "run", "uvicorn", "app.main:app", "--host", "127.0.0.1", "--port", String(PORT.api)],
    { cwd: API_DIR, extraEnv: apiEnv },
  );

  log(`next dev を起こします（${WEB_ORIGIN}）`);
  start("web", "pnpm", ["exec", "next", "dev", "--port", String(PORT.web)], {
    cwd: WEB_DIR,
    // E2E_NEXT_DEV: 開発用ボタン（N）を出さない（next.config.ts の devIndicators）
    extraEnv: { API_ORIGIN, NEXT_TELEMETRY_DISABLED: "1", E2E_NEXT_DEV: "1" },
  });

  await waitFor("モック vLLM", `${VLLM_URL}/health`);
  await waitFor("Backend", `${API_ORIGIN}/api/health`);

  log(`ログイン済みのセッションを作ります（${LOGIN}）`);
  const seedArgs = ["--login", LOGIN, ...(ROLE ? ["--role", ROLE] : [])];
  const session = run("uv", ["--directory", API_DIR, "run", "python", "-m", "tests.seed_session", ...seedArgs], {
    cwd: API_DIR,
    extraEnv: apiEnv,
    capture: true,
  })
    .trim()
    .split("\n")[0];
  if (!session) throw new Error("seed_session がトークンを出しませんでした");

  // /login はログイン不要の画面なので、コンパイルが済めば 200 になる
  await waitFor("next dev", `${WEB_ORIGIN}/login`, { timeoutMs: 180_000 });

  log(`playwright test ${SPEC}`);
  const res = spawnSync("pnpm", ["exec", "playwright", "test", ...SPECS, ...playwrightArgs], {
    cwd: WEB_DIR,
    env: { ...env, E2E_BASE_URL: WEB_ORIGIN, E2E_SESSION: session, E2E_VLLM_URL: VLLM_URL },
    stdio: "inherit",
  });
  return res.status ?? 1;
}

let code = 1;
try {
  code = await main();
} catch (e) {
  console.error(`[e2e] ${e instanceof Error ? e.message : e}`);
  code = 1;
} finally {
  await cleanup(code !== 0);
}
process.exit(code);
