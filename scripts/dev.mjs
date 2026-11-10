#!/usr/bin/env node
// pnpm start:dev — 開発用の起動。
//   db（compose）→ alembic upgrade head → api（uvicorn --reload）と web（next dev）を起こす。
//   ポートが埋まっていれば中断し、ほかの端末のサーバーを潰さない。vLLM は起こさない（案内だけ）。
//   Ctrl-C で web と api を止め、db は stop する（データは残る）。
import { loadConfig } from "./config.mjs";
import {
  checkArgs,
  ensurePortsFree,
  log,
  logOrigins,
  noticeVllm,
  prepareDb,
  start,
  stopDb,
  supervise,
} from "./proc.mjs";

const cfg = loadConfig("dev");
checkArgs("pnpm start:dev", { "--keep-db": "止めるときに db を stop しない" });
const keepDb = process.argv.includes("--keep-db");

async function main() {
  await ensurePortsFree(cfg);
  prepareDb(cfg);
  await noticeVllm("dev", cfg.vllm.url);

  const api = start("api", "uv", [
    "--directory", "apps/api", "run", "uvicorn", "app.main:app", "--reload",
    "--host", cfg.api.host, "--port", String(cfg.api.port),
  ]);
  const web = start("web", "pnpm", [
    "--dir", "apps/web", "exec", "next", "dev",
    "--hostname", cfg.frontend.host, "--port", String(cfg.frontend.port),
  ]);
  supervise([api, web], () => {
    if (!keepDb) stopDb();
  });

  logOrigins("dev", cfg);
}

main().catch((err) => {
  log("dev", `中断しました: ${err.message}`);
  process.exit(1);
});
