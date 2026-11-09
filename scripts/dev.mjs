#!/usr/bin/env node
// pnpm start:dev — 開発用の起動。
//   db（compose）→ alembic upgrade head → api（uvicorn --reload）と web（next dev）を起こす。
//   ポートが埋まっていれば中断し、ほかの端末のサーバーを潰さない。vLLM は起こさない（案内だけ）。
//   Ctrl-C で web と api を止め、db は stop する（データは残る）。
import { loadConfig } from "./config.mjs";
import { log, portInUse, run, start, supervise, vllmState } from "./proc.mjs";

const cfg = loadConfig("dev");
const keepDb = process.argv.includes("--keep-db");

async function main() {
  for (const [tag, port] of [
    ["web", cfg.frontend.port],
    ["api", cfg.api.port],
  ]) {
    if (await portInUse(port)) {
      throw new Error(
        `ポート ${port}（${tag}）は使われています。止めるか、${tag === "web" ? "FRONTEND_PORT" : "API_PORT"} で別のポートを指定してください`,
      );
    }
  }

  run("db", "docker", ["compose", "--profile", "db", "up", "-d", "--wait", "db"]);
  run("db", "uv", ["--directory", "apps/api", "run", "alembic", "upgrade", "head"]);

  const state = await vllmState(cfg.vllm.url);
  if (state !== "ready") {
    log(
      "dev",
      [
        `vLLM（${cfg.vllm.url}）は${state === "stopped" ? "動いていません" : "読み込み中です"}。画面と DB は動きますが、生成のジョブは失敗します。`,
        "起こすときは別の端末で ./setup.sh --background を実行してください（GPU を使います）。",
      ].join("\n"),
    );
  } else {
    log("dev", `vLLM（${cfg.vllm.url}）は ready です`);
  }

  const api = start("api", "uv", [
    "--directory", "apps/api", "run", "uvicorn", "app.main:app", "--reload",
    "--host", cfg.api.host, "--port", String(cfg.api.port),
  ]);
  const web = start("web", "pnpm", [
    "--dir", "apps/web", "exec", "next", "dev",
    "--hostname", cfg.frontend.host, "--port", String(cfg.frontend.port),
  ]);
  supervise([api, web], () => {
    if (!keepDb) {
      try {
        run("db", "docker", ["compose", "--profile", "db", "stop", "db"]);
      } catch (err) {
        log("db", err.message);
      }
    }
  });

  log("dev", `画面: http://localhost:${cfg.frontend.port}`);
  for (const origin of cfg.origins.filter((o) => !/localhost|127\.0\.0\.1/.test(o))) {
    log("dev", `LAN から: ${origin}`);
  }
}

main().catch((err) => {
  log("dev", `中断しました: ${err.message}`);
  process.exit(1);
});
