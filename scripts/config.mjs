// .config/config.<env>.json と .env を読み、起動に使う環境変数へ展開する。
// 優先順位: 実行時の環境変数 > .env > config.<env>.local.json > config.<env>.json
// Node の標準モジュールだけで書く（ルートの package.json は依存を持たない）。
import { existsSync, readFileSync } from "node:fs";
import { networkInterfaces } from "node:os";
import { dirname, join, resolve } from "node:path";
import { fileURLToPath } from "node:url";
import { parseEnv } from "node:util";

export const ROOT = join(dirname(fileURLToPath(import.meta.url)), "..");

function readJson(path) {
  if (!existsSync(path)) return {};
  try {
    return JSON.parse(readFileSync(path, "utf8"));
  } catch (err) {
    throw new Error(`${path} を JSON として読めません: ${err.message}`);
  }
}

function merge(base, over) {
  const out = { ...base };
  for (const [key, value] of Object.entries(over)) {
    const isObj = value && typeof value === "object" && !Array.isArray(value);
    out[key] = isObj ? merge(base[key] ?? {}, value) : value;
  }
  return out;
}

// Docker・仮想ブリッジのインターフェース（LAN からは届かない）
const VIRTUAL_IFACE = /^(docker|br-|veth|virbr|lxc|cni|flannel|tailscale|zt)/;

/** LAN の IPv4 アドレス（内部・リンクローカル・仮想ブリッジを除く）。 */
export function lanAddresses() {
  const out = [];
  for (const [name, list] of Object.entries(networkInterfaces())) {
    if (VIRTUAL_IFACE.test(name)) continue;
    for (const addr of list ?? []) {
      if (addr.family === "IPv4" && !addr.internal && !addr.address.startsWith("169.254.")) {
        out.push(addr.address);
      }
    }
  }
  return out;
}

/** 既に入っている環境変数を上書きしないで .env を取り込む。 */
function loadDotEnv(env) {
  const path = join(ROOT, ".env");
  if (!existsSync(path)) return;
  for (const [key, value] of Object.entries(parseEnv(readFileSync(path, "utf8")))) {
    if (env[key] === undefined) env[key] = value;
  }
}

/**
 * 設定を読み、process.env に足りない値を書き込んで返す。
 * @param {"dev"|"local"|"container"} name
 */
export function loadConfig(name, env = process.env) {
  const cfgDir = join(ROOT, ".config");
  const cfg = merge(
    readJson(join(cfgDir, `config.${name}.json`)),
    readJson(join(cfgDir, `config.${name}.local.json`)),
  );
  loadDotEnv(env);

  const set = (key, value) => {
    if (env[key] === undefined || env[key] === "") env[key] = String(value);
  };
  set("FRONTEND_HOST", cfg.frontend?.host ?? "0.0.0.0");
  set("FRONTEND_PORT", cfg.frontend?.port ?? 3000);
  set("API_HOST", cfg.api?.host ?? "127.0.0.1");
  set("API_PORT", cfg.api?.port ?? 8000);
  set("DB_PORT", cfg.db?.port ?? 5432);
  set("VLLM_URL", cfg.vllm?.url ?? "http://127.0.0.1:8091");
  set("API_ORIGIN", `http://127.0.0.1:${env.API_PORT}`);
  set("DB_PASSWORD", "atelier");
  // 起動方法ごとに DB と画像の置き場所を分ける（#59）。DB は同じ Postgres の中で名前を変え、
  // 画像は dev・local がリポジトリの data/<env>/、container がボリューム（compose.yaml）
  set("DB_NAME", cfg.db?.name ?? `atelier_${name}`);
  set(
    "DATABASE_URL",
    `postgresql+psycopg://atelier:${encodeURIComponent(env.DB_PASSWORD)}@127.0.0.1:${env.DB_PORT}/${env.DB_NAME}`,
  );
  if (name !== "container") set("DATA_DIR", resolve(ROOT, cfg.data?.dir ?? join("data", name)));

  const port = env.FRONTEND_PORT;
  const origins = [`http://localhost:${port}`, `http://127.0.0.1:${port}`];
  if (env.FRONTEND_HOST === "0.0.0.0") {
    for (const ip of lanAddresses()) origins.push(`http://${ip}:${port}`);
  }
  origins.push(...(cfg.origins ?? []));
  set("ALLOWED_ORIGINS", [...new Set(origins)].join(","));

  return {
    name,
    frontend: { host: env.FRONTEND_HOST, port: Number(env.FRONTEND_PORT) },
    api: { host: env.API_HOST, port: Number(env.API_PORT), origin: env.API_ORIGIN },
    db: { port: Number(env.DB_PORT), name: env.DB_NAME },
    // 画像の置き場所（ホストの起動だけ。container はボリューム）
    dataDir: name === "container" ? null : env.DATA_DIR,
    // hostUrl: コンテナからホストの vLLM へつなぐ URL（start:container --no-vllm）
    vllm: { url: env.VLLM_URL, hostUrl: cfg.vllm?.hostUrl },
    origins: env.ALLOWED_ORIGINS.split(","),
  };
}

// 直接実行すると、展開した結果を表示する（秘密は出さない）。
if (import.meta.url === `file://${process.argv[1]}`) {
  const cfg = loadConfig(process.argv[2] ?? "dev");
  console.log(JSON.stringify(cfg, null, 2));
}
