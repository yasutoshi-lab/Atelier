#!/usr/bin/env node
// pnpm start:local — ホストで本番に近い形で起こす。
//   db（compose）→ alembic upgrade head → web を next build → api（uvicorn。--reload なし）と web（next start）を起こす。
//   ポートが埋まっていれば中断し、ほかの端末のサーバーを潰さない。vLLM は起こさない（案内だけ）。
//   Ctrl-C で web と api を止め、db は stop する（データは残る。--keep-db で起こしたまま）。
//   --no-build で build を飛ばす（前回の .next をそのまま使う。API_PORT を変えたときは build し直す）。
//
// next.config.ts の rewrites（/api/* の中継先 = API_ORIGIN）は build のときに焼き込まれるので、
// build と start は同じ設定（.config/config.local.json と環境変数）で行う。
import { loadConfig } from "./config.mjs";
import {
  checkArgs,
  ensurePortsFree,
  log,
  logOrigins,
  noticeVllm,
  prepareDb,
  run,
  start,
  stopDb,
  supervise,
} from "./proc.mjs";

const cfg = loadConfig("local");
checkArgs("pnpm start:local", {
  "--keep-db": "止めるときに db を stop しない",
  "--no-build": "next build を飛ばす（前回の .next を使う）",
});
const keepDb = process.argv.includes("--keep-db");
const skipBuild = process.argv.includes("--no-build");

async function main() {
  await ensurePortsFree(cfg);
  prepareDb(cfg);
  await noticeVllm("local", cfg.vllm.url);

  // コンテナ用の standalone（docker/Dockerfile.web）にはしない
  const buildEnv = { ...process.env, NODE_ENV: "production" };
  delete buildEnv.NEXT_OUTPUT;
  if (skipBuild) {
    log("web", "build を飛ばします（--no-build）");
  } else {
    log("web", `next build（/api/* の中継先: ${cfg.api.origin}）`);
    run("web", "pnpm", ["--dir", "apps/web", "exec", "next", "build"], { env: buildEnv });
  }
  // build の間にほかの端末がポートを使い始めていないか、もう一度確かめる
  await ensurePortsFree(cfg);

  const api = start("api", "uv", [
    "--directory", "apps/api", "run", "uvicorn", "app.main:app",
    "--host", cfg.api.host, "--port", String(cfg.api.port),
  ]);
  const web = start(
    "web",
    "pnpm",
    [
      "--dir", "apps/web", "exec", "next", "start",
      "--hostname", cfg.frontend.host, "--port", String(cfg.frontend.port),
    ],
    { env: buildEnv },
  );
  supervise(
    [api, web],
    () => {
      if (!keepDb) stopDb();
    },
    "local",
  );

  logOrigins("local", cfg);
}

main().catch((err) => {
  log("local", `中断しました: ${err.message}`);
  process.exit(1);
});
