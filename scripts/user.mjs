#!/usr/bin/env node
// pnpm user:create — メールアドレスとパスワードの利用者を作る（GitHub を使わない。#99）。
//   .config/config.<env>.json と .env から DATABASE_URL を組み立て、db（compose）を起こして
//   マイグレーションしてから、apps/api の app.cli.create_user を流す。db は起こしたまま残す。
//
//   pnpm user:create --email me@example.com --name 管理者 --role admin
//   pnpm user:create --env dev --email ...     # pnpm start:dev の DB に作る（既定は local）
//
// --env 以外の引数は、そのまま app.cli.create_user に渡す（--role・--must-change・--update・--password-stdin）。
// container の DB には、compose の api コンテナの中で流す（doc/setup.md）。
import { loadConfig } from "./config.mjs";
import { log, prepareDb, run } from "./proc.mjs";

const ENVS = ["local", "dev"];
const rest = process.argv.slice(2).filter((a) => a !== "--");
let env = "local";
const i = rest.indexOf("--env");
if (i >= 0) {
  env = rest[i + 1];
  rest.splice(i, 2);
}
if (!ENVS.includes(env)) {
  log("user", `--env は ${ENVS.join(" / ")} のどれかにしてください（container は doc/setup.md）`);
  process.exit(2);
}

try {
  const cfg = loadConfig(env);
  prepareDb(cfg);
  run("user", "uv", ["--directory", "apps/api", "run", "python", "-m", "app.cli.create_user", ...rest]);
} catch (err) {
  log("user", `中断しました: ${err.message}`);
  process.exit(1);
}
