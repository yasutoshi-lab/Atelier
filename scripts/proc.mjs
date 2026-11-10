// 起動スクリプト（dev.mjs・local.mjs・container.mjs）の共通部品。Node の標準モジュールだけで書く。
import { spawn, spawnSync } from "node:child_process";
import { connect } from "node:net";
import { ROOT } from "./config.mjs";

const COLORS = { web: 36, api: 35, db: 34, dev: 33, local: 33, container: 33 };

export function log(tag, message) {
  const color = COLORS[tag] ?? 37;
  for (const line of String(message).split("\n")) {
    console.log(`\x1b[${color}m[${tag}]\x1b[0m ${line}`);
  }
}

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
export function supervise(children, onExit = () => {}) {
  let stopping = false;
  const stop = (code) => {
    if (stopping) return;
    stopping = true;
    for (const child of children) {
      if (child.exitCode === null) {
        try {
          process.kill(-child.pid, "SIGTERM");
        } catch {
          /* もう終わっている */
        }
      }
    }
    setTimeout(() => {
      for (const child of children) {
        if (child.exitCode === null) {
          try {
            process.kill(-child.pid, "SIGKILL");
          } catch {
            /* もう終わっている */
          }
        }
      }
    }, 5000).unref();
    Promise.all(
      children.map((c) => (c.exitCode === null ? new Promise((r) => c.once("exit", r)) : null)),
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
        log("dev", `プロセス ${i} が終了しました（code=${code} signal=${signal}）。ほかも止めます`);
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
