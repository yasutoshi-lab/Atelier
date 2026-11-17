// 起動スクリプト（dev.mjs・local.mjs・container.mjs）の共通部品。Node の標準モジュールだけで書く。
import { spawn, spawnSync } from "node:child_process";
import { existsSync } from "node:fs";
import { connect } from "node:net";
import { join } from "node:path";
import { ROOT } from "./config.mjs";

const COLORS = { web: 36, api: 35, db: 34, dev: 33, local: 33, container: 33 };
// 端末でないとき（systemd の journal・ファイルへのリダイレクト）は色を付けない
const USE_COLOR = process.stdout.isTTY;

export function log(tag, message) {
  const color = COLORS[tag] ?? 37;
  const label = USE_COLOR ? `\x1b[${color}m[${tag}]\x1b[0m` : `[${tag}]`;
  for (const line of String(message).split("\n")) {
    console.log(`${label} ${line}`);
  }
}

/** まだ動いている子プロセスか。シグナルで終わったときは exitCode が null のままで、signalCode が入る。 */
const alive = (child) => child.exitCode === null && child.signalCode === null;

/** ポートに誰かが待ち受けていれば true。 */
export function portInUse(port, host = "127.0.0.1") {
  return new Promise((resolve) => {
    const sock = connect({ port, host });
    sock.setTimeout(500);
    sock.once("connect", () => {
      sock.destroy();
      resolve(true);
    });
    sock.once("timeout", () => {
      sock.destroy();
      resolve(false);
    });
    sock.once("error", () => resolve(false));
  });
}

/** 前景で実行し、失敗したら中断する。 */
export function run(tag, cmd, args, opts = {}) {
  log(tag, `$ ${cmd} ${args.join(" ")}`);
  const res = spawnSync(cmd, args, { cwd: ROOT, stdio: "inherit", ...opts });
  if (res.error) throw new Error(`${cmd} を実行できません: ${res.error.message}`);
  if (res.status !== 0) throw new Error(`${cmd} ${args.join(" ")} が終了コード ${res.status} で失敗しました`);
}

/** 行頭に [tag] を付けて出力をまとめる子プロセスを起こす。 */
export function start(tag, cmd, args, opts = {}) {
  log(tag, `$ ${cmd} ${args.join(" ")}`);
  const child = spawn(cmd, args, {
    cwd: ROOT,
    stdio: ["ignore", "pipe", "pipe"],
    detached: true, // プロセスグループごと止めるため
    ...opts,
  });
  for (const stream of [child.stdout, child.stderr]) {
    let buf = "";
    stream.setEncoding("utf8");
    stream.on("data", (chunk) => {
      buf += chunk;
      const lines = buf.split("\n");
      buf = lines.pop();
      for (const line of lines) log(tag, line);
    });
    stream.on("end", () => buf && log(tag, buf));
  }
  return child;
}

/** 子プロセスをまとめて管理し、Ctrl-C かどれかの終了で全部止める。 */
export function supervise(children, onExit = () => {}, tag = "dev") {
  let stopping = false;
  const stop = (code) => {
    if (stopping) return;
    stopping = true;
    for (const child of children) {
      if (alive(child)) {
        try {
          process.kill(-child.pid, "SIGTERM");
        } catch {
          /* もう終わっている */
        }
      }
    }
    setTimeout(() => {
      for (const child of children) {
        if (alive(child)) {
          try {
            process.kill(-child.pid, "SIGKILL");
          } catch {
            /* もう終わっている */
          }
        }
      }
    }, 5000).unref();
    Promise.all(
      children.map((c) => (alive(c) ? new Promise((r) => c.once("exit", r)) : null)),
    ).then(() => {
      onExit();
      process.exit(code);
    });
  };
  process.on("SIGINT", () => stop(0));
  process.on("SIGTERM", () => stop(0));
  for (const [i, child] of children.entries()) {
    child.on("exit", (code, signal) => {
      if (!stopping) {
        log(tag, `プロセス ${i} が終了しました（code=${code} signal=${signal}）。ほかも止めます`);
        stop(code ?? 1);
      }
    });
  }
}

/** vLLM の状態を返す（ready / stopped）。起こしはしない。 */
export async function vllmState(url) {
  try {
    const res = await fetch(new URL("/health", url), { signal: AbortSignal.timeout(2000) });
    return res.ok ? "ready" : "loading";
  } catch {
    return "stopped";
  }
}

/** web と api のポートが空いているか確かめ、埋まっていれば中断する（ほかの端末のサーバーを潰さない）。 */
export async function ensurePortsFree(cfg) {
  for (const [tag, port, env] of [
    ["web", cfg.frontend.port, "FRONTEND_PORT"],
    ["api", cfg.api.port, "API_PORT"],
  ]) {
    if (await portInUse(port)) {
      throw new Error(`ポート ${port}（${tag}）は使われています。止めるか、${env} で別のポートを指定してください`);
    }
  }
}

/**
 * compose の db を起こし、起動方法の DB が無ければ作ってマイグレーションを流す（start:dev・start:local）。
 * DB の名前と画像の置き場所は cfg（scripts/config.mjs）が起動方法ごとに決める。
 */
export function prepareDb(cfg) {
  run("db", "docker", ["compose", "--profile", "db", "up", "-d", "--wait", "db"]);
  run("db", "uv", ["--directory", "apps/api", "run", "python", "-m", "app.db.ensure"]);
  run("db", "uv", ["--directory", "apps/api", "run", "alembic", "upgrade", "head"]);
  log("db", `DB: ${cfg.db.name}・画像: ${cfg.dataDir}`);
  noticeLegacyData();
}

/** 起動方法ごとに分ける前（#59 より前）の data/ の直下に画像が残っていれば、移す手順を案内する。 */
export function noticeLegacyData() {
  const legacy = ["images", "thumbs", "uploads", "marks"].filter((d) => existsSync(join(ROOT, "data", d)));
  if (legacy.length === 0) return;
  log(
    "db",
    `data/ の直下に以前の配置の画像（${legacy.join("・")}）が残っています。今は data/<起動方法>/ を使います。` +
      "移す手順は doc/setup.md の「起動方法ごとのデータ」にあります",
  );
}

/** db を stop する（データは残る）。止められなくても中断はしない。 */
export function stopDb() {
  try {
    run("db", "docker", ["compose", "--profile", "db", "stop", "db"]);
  } catch (err) {
    log("db", err.message);
  }
}

/** vLLM の状態を見て、動いていなければ案内だけ出す（GPU を使う処理は黙って始めない）。 */
export async function noticeVllm(tag, url) {
  const state = await vllmState(url);
  if (state === "ready") {
    const info = await vllmInfo(url);
    const model = info ? ` · ${[info.model_type, info.model, info.quant, info.offload].filter(Boolean).join(" · ")}` : "";
    log(tag, `vLLM（${url}）は ready です${model}`);
    return;
  }
  log(
    tag,
    [
      `vLLM（${url}）は${state === "stopped" ? "動いていません" : "読み込み中です"}。画面と DB は動きますが、生成のジョブは失敗します。`,
      "この端末で動かすときは、別のターミナルで ./setup.sh --background を実行してください（GPU を使います）。",
      "別の端末の vLLM につなぐときは、その端末で起動し、SSH のポートフォワードがつながっているかを確かめてください" +
        "（doc/setup.md「vLLM を別の端末で動かす」）。",
    ].join("\n"),
  );
}

/** vLLM の起動の構成（プラグインの GET /v1/atelier/server。#141）。読めなければ null。 */
export async function vllmInfo(url) {
  try {
    const res = await fetch(new URL("/v1/atelier/server", url), { signal: AbortSignal.timeout(2000) });
    return res.ok ? await res.json() : null;
  } catch {
    return null;
  }
}

/** 画面の URL（localhost と LAN）を出す。 */
export function logOrigins(tag, cfg) {
  log(tag, `画面: http://localhost:${cfg.frontend.port}`);
  for (const origin of cfg.origins.filter((o) => !/localhost|127\.0\.0\.1/.test(o))) {
    log(tag, `LAN から: ${origin}`);
  }
}

/**
 * 起動スクリプトの引数を確かめる。--help / -h なら使い方を出して終了し、知らない引数なら中断する。
 * 知らない引数のまま起動を始めて、サーバーやイメージの build が走るのを防ぐ。
 * @param {string} name 表示名（pnpm start:dev など）
 * @param {Record<string, string>} options 引数 → 説明
 * @param {string[]} args 確かめる引数
 */
export function checkArgs(name, options, args = process.argv.slice(2)) {
  const usage = [
    `使い方: ${name} [オプション]`,
    ...Object.entries(options).map(([opt, desc]) => `  ${opt.padEnd(28)} ${desc}`),
    "ポート・URL は .config/ と環境変数で変える（.config/README.md）",
  ].join("\n");
  for (const a of args) {
    if (a === "--help" || a === "-h") {
      console.log(usage);
      process.exit(0);
    }
    if (!(a in options)) {
      console.error(`不明な引数: ${a}\n${usage}`);
      process.exit(2);
    }
  }
}
