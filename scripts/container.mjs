#!/usr/bin/env node
// pnpm start:container — db・vllm・api・web をすべてコンテナで起こす。
//   前提の確認（docker・compose・NVIDIA の runtime・.env の SESSION_SECRET・HF キャッシュのモデル・ポート）
//   → docker compose -f compose.yaml -f docker/compose.container.yaml --profile all up --build
//   Ctrl-C で全部止まる（compose が止める。データはボリューム atelier-db・atelier-data に残る）。
//
// オプション:
//   --no-vllm   vLLM のコンテナを起こさない（--profile app で db・api・web だけ）。api は VLLM_URL
//               （既定 http://host.docker.internal:8091 = ホストの vLLM）へつなぐ。ホストの vLLM は 127.0.0.1 で
//               待ち受けているとコンテナから届かないので、HOST=0.0.0.0（scripts/serve.sh）などで起こす。
//               vLLM が無くても画面と DB は動く（生成のジョブは失敗する）
//   --check     前提の確認だけして終わる
//   -- <引数>   docker compose up にそのまま渡す（例: -- -d で裏で動かす）
//
// ホストへ公開するのは web の FRONTEND_PORT（既定 3000）だけ。compose のプロジェクト名は COMPOSE_PROJECT_NAME で変えられる。
import { spawn, spawnSync } from "node:child_process";
import { existsSync, readFileSync } from "node:fs";
import { join } from "node:path";
import { parseEnv } from "node:util";
import { ROOT, loadConfig } from "./config.mjs";
import { checkArgs, log, portInUse } from "./proc.mjs";

const argv = process.argv.slice(2);
const sep = argv.indexOf("--");
const own = sep === -1 ? argv : argv.slice(0, sep);
const passthrough = sep === -1 ? [] : argv.slice(sep + 1);
const noVllm = own.includes("--no-vllm");
const checkOnly = own.includes("--check");
checkArgs(
  "pnpm start:container",
  {
    "--no-vllm": "vLLM のコンテナを起こさない（web・api・db だけ）",
    "--check": "前提を確かめるだけで起動しない",
    "-- <引数>": "後ろを docker compose up に渡す",
  },
  own,
);

const userVllmUrl = process.env.VLLM_URL;
const cfg = loadConfig("container");
const env = process.env;

function capture(cmd, args) {
  const res = spawnSync(cmd, args, { cwd: ROOT, encoding: "utf8" });
  if (res.error) return { ok: false, out: "", err: res.error.message };
  return { ok: res.status === 0, out: res.stdout.trim(), err: res.stderr.trim() };
}

/** HF キャッシュにモデル（GGUF と、ベースモデルの text encoder・VAE ほか）があるか。autoconfig.py と同じ場所を見る。 */
function checkModels() {
  const code = `
import json, sys
sys.path.insert(0, "scripts")
import autoconfig as a
m = a.get_model()
hub = a.hf_hub_cache()
base = hub / ("models--" + a.base_repo(m.key)[0].replace("/", "--")) / "snapshots"
print(json.dumps({
    "model": m.key, "label": m.label, "hub": str(hub), "base_repo": a.base_repo(m.key)[0],
    "quants": a.local_quants(m.key),
    "base": base.is_dir() and any((d / "model_index.json").is_file() for d in base.iterdir()),
}))
`;
  const res = capture("python3", ["-c", code]);
  if (!res.ok) throw new Error(`HF キャッシュを確かめられません（python3 scripts/autoconfig.py）: ${res.err || res.out}`);
  return JSON.parse(res.out);
}

async function preflight() {
  const problems = [];

  const docker = capture("docker", ["version", "--format", "{{.Server.Version}}"]);
  if (!docker.ok) {
    throw new Error(`docker が使えません（${docker.err || "docker version が失敗"}）。Docker を入れて、このユーザーで docker を使えるようにしてください`);
  }
  const compose = capture("docker", ["compose", "version", "--short"]);
  if (!compose.ok) throw new Error("docker compose（v2 以上）が使えません");
  log("container", `docker ${docker.out}・compose ${compose.out}`);

  // api のコンテナへは .env を env_file で渡す（compose.yaml）。シェルの環境変数だけにあっても届かないので、.env を見る
  const dotenvPath = join(ROOT, ".env");
  const dotenv = existsSync(dotenvPath) ? parseEnv(readFileSync(dotenvPath, "utf8")) : null;
  const secret = dotenv?.SESSION_SECRET ?? "";
  if (Buffer.byteLength(secret) < 32) {
    problems.push(
      !dotenv
        ? ".env がありません。cp .env.example .env して、SESSION_SECRET に openssl rand -hex 32 の値を書いてください"
        : secret
          ? "SESSION_SECRET が短すぎます（32 バイト以上）。.env を直してください（例: openssl rand -hex 32）"
          : "SESSION_SECRET が .env にありません（コンテナへは .env から渡します）。openssl rand -hex 32 の値を書いてください",
    );
  }

  if (!noVllm) {
    const runtimes = capture("docker", ["info", "--format", "{{json .Runtimes}}"]);
    if (!runtimes.ok || !runtimes.out.includes('"nvidia"')) {
      problems.push(
        "Docker に NVIDIA の runtime が見えません。NVIDIA Container Toolkit を入れ、sudo nvidia-ctk runtime configure --runtime=docker && sudo systemctl restart docker を実行してください（vLLM 抜きで試すなら --no-vllm）",
      );
    }
    if (!capture("nvidia-smi", ["-L"]).ok) {
      problems.push("nvidia-smi が動きません（NVIDIA ドライバ）。vLLM 抜きで試すなら --no-vllm");
    }
    const models = checkModels();
    env.HF_HUB_CACHE_HOST ??= models.hub;
    if (models.quants.length === 0 || !models.base) {
      const missing = [
        models.quants.length === 0 ? `${models.label}の GGUF` : null,
        models.base ? null : `ベースモデル（${models.base_repo}）`,
      ].filter(Boolean);
      problems.push(
        `HF キャッシュ（${models.hub}）に ${missing.join(" と ")} がありません。コンテナの中では取得しないので、先にホストで ./setup.sh --no-serve を実行してください`,
      );
    } else if (env.QWEN_QUANT && !models.quants.includes(env.QWEN_QUANT)) {
      problems.push(`QWEN_QUANT=${env.QWEN_QUANT} の GGUF がキャッシュにありません（あるのは ${models.quants.join(" / ")}）`);
    } else {
      log("container", `モデル: ${models.label}（取得済み: ${models.quants.join(" / ")}）・HF キャッシュ ${models.hub}（読み取り専用でマウント）`);
    }
  }

  if (await portInUse(cfg.frontend.port)) {
    problems.push(`ポート ${cfg.frontend.port}（web）は使われています。止めるか、FRONTEND_PORT で別のポートを指定してください`);
  }

  if (problems.length > 0) {
    throw new Error(["前提が揃っていません:", ...problems.map((p) => `  - ${p}`)].join("\n"));
  }
}

async function main() {
  await preflight();

  // compose.yaml に渡す値（compose がこのプロセスの環境変数から展開する）
  env.FRONTEND_BIND = cfg.frontend.host;
  env.CONTAINER_DATABASE_URL = `postgresql+psycopg://atelier:${encodeURIComponent(env.DB_PASSWORD)}@db:5432/${cfg.db.name}`;
  if (noVllm) {
    env.VLLM_URL = userVllmUrl || cfg.vllm.hostUrl || "http://host.docker.internal:8091";
    if (/\/\/(localhost|127\.0\.0\.1)[:/]/.test(env.VLLM_URL)) {
      log("container", `VLLM_URL=${env.VLLM_URL} はコンテナの中では api 自身を指します。ホストの vLLM なら http://host.docker.internal:<port> にしてください`);
    }
    log("container", `vLLM のコンテナは起こしません。api は ${env.VLLM_URL} へつなぎます`);
  } else {
    env.VLLM_URL = "http://vllm:8091";
  }

  if (checkOnly) {
    log("container", "前提は揃っています（--check）");
    return;
  }

  const args = [
    "compose", "-f", "compose.yaml", "-f", "docker/compose.container.yaml",
    "--profile", noVllm ? "app" : "all",
    "up", "--build", ...passthrough,
  ];
  log("container", `$ docker ${args.join(" ")}`);
  log("container", `画面: http://localhost:${cfg.frontend.port}`);
  for (const origin of cfg.origins.filter((o) => !/localhost|127\.0\.0\.1/.test(o))) {
    log("container", `LAN から: ${origin}`);
  }
  if (!noVllm) {
    log("container", "vLLM はモデルの読み込みに数分かかります（その間、画面のサーバーの状態は「読み込み中」）");
  }

  const child = spawn("docker", args, { cwd: ROOT, stdio: "inherit", env });
  // Ctrl-C は端末のプロセスグループ全体に届く。compose が自分でコンテナを止めるので、ここでは終わるのを待つだけ
  process.on("SIGINT", () => {});
  process.on("SIGTERM", () => child.kill("SIGTERM"));
  child.on("exit", (code, signal) => process.exit(code ?? (signal ? 1 : 0)));
}

main().catch((err) => {
  log("container", `中断しました: ${err.message}`);
  process.exit(1);
});
