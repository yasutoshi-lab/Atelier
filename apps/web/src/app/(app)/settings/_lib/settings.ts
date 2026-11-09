// 設定（ui-requirements 5.6 節）。アカウントに保存する（GET・PUT /api/me/settings の settings）。
// Backend は中身の形を決めないので、形と既定値はここが正本。読めない値は既定に戻す。
// 生成画面の既定値（縦横比・枚数）は、端末にも控え（localStorage）を置き、生成画面が同期で読めるようにする。

import { ASPECTS, FORM_STORAGE_KEY, type Aspect } from "@/lib/persist";

export const SETTINGS_KEY = "/api/me/settings";
export const SETTINGS_CACHE_KEY = "atelier:settings:v1";

export type Theme = "os" | "light" | "dark";
export type AppSettings = {
  theme: Theme;
  language: "ja" | "en";
  generate: {
    aspect: Aspect;
    n: number;
    /** 翻訳の既定の向き */
    translate: "en" | "ja";
    /** ステップ数・CFG にサーバーのモデルの推奨値を使う */
    use_model_defaults: boolean;
    /** 「詳細」を開いた状態で始める */
    open_details: boolean;
  };
  library: { columns: 4 | 6 | 8; thumb: "keep" | "square" };
  notify: { in_app: boolean; browser: boolean; sound: boolean };
};

export const DEFAULT_SETTINGS: AppSettings = {
  theme: "os",
  language: "ja",
  generate: { aspect: "ref", n: 1, translate: "en", use_model_defaults: true, open_details: false },
  library: { columns: 6, thumb: "keep" },
  notify: { in_app: true, browser: false, sound: false },
};

function obj(v: unknown): Record<string, unknown> {
  return typeof v === "object" && v !== null && !Array.isArray(v) ? (v as Record<string, unknown>) : {};
}

function pick<T>(v: unknown, allowed: readonly T[], d: T): T {
  return allowed.includes(v as T) ? (v as T) : d;
}

function bool(v: unknown, d: boolean): boolean {
  return typeof v === "boolean" ? v : d;
}

/** 保存された値（何が入っていてもよい）→ 設定。 */
export function parseSettings(raw: unknown): AppSettings {
  const r = obj(raw);
  const g = obj(r.generate);
  const l = obj(r.library);
  const n = obj(r.notify);
  const D = DEFAULT_SETTINGS;
  return {
    theme: pick(r.theme, ["os", "light", "dark"] as const, D.theme),
    language: pick(r.language, ["ja", "en"] as const, D.language),
    generate: {
      aspect: pick(g.aspect, ASPECTS, D.generate.aspect),
      n: pick(g.n, [1, 2, 3, 4], D.generate.n),
      translate: pick(g.translate, ["en", "ja"] as const, D.generate.translate),
      use_model_defaults: bool(g.use_model_defaults, D.generate.use_model_defaults),
      open_details: bool(g.open_details, D.generate.open_details),
    },
    library: {
      columns: pick(l.columns, [4, 6, 8] as const, D.library.columns),
      thumb: pick(l.thumb, ["keep", "square"] as const, D.library.thumb),
    },
    notify: {
      in_app: bool(n.in_app, D.notify.in_app),
      browser: bool(n.browser, D.notify.browser),
      sound: bool(n.sound, D.notify.sound),
    },
  };
}

/**
 * PUT の本文。Backend は丸ごと置き換えるので、この画面が知らない項目（ほかの版が足したもの）は
 * 前の値から残す。
 */
export function settingsBody(next: AppSettings, previous: Record<string, unknown> = {}): { settings: Record<string, unknown> } {
  return { settings: { ...previous, ...next } };
}

/** 項目ごとの差し替え（generate.n のような 1 段下も） */
export function updateSettings<K extends keyof AppSettings>(s: AppSettings, key: K, value: Partial<AppSettings[K]> | AppSettings[K]): AppSettings {
  const cur = s[key];
  const merged = typeof cur === "object" && cur !== null ? { ...cur, ...(value as object) } : value;
  return { ...s, [key]: merged } as AppSettings;
}

// ── 端末の控え（生成画面が同期で読む） ──

function storage(): Storage | null {
  try {
    return typeof window === "undefined" ? null : window.localStorage;
  } catch {
    return null;
  }
}

export function cacheSettings(s: AppSettings, store: Storage | null = storage()): void {
  try {
    store?.setItem(SETTINGS_CACHE_KEY, JSON.stringify(s));
  } catch {
    // 黙る
  }
}

export function cachedSettings(store: Storage | null = storage()): AppSettings {
  try {
    return parseSettings(JSON.parse(store?.getItem(SETTINGS_CACHE_KEY) ?? "null"));
  } catch {
    return DEFAULT_SETTINGS;
  }
}

/** 生成画面の「既定に戻す」と、入力がまだ保存されていないときの初期値（縦横比・枚数） */
export function generateDefaults(store: Storage | null = storage()): { aspect: Aspect; n: number } {
  const g = cachedSettings(store).generate;
  return { aspect: g.aspect, n: g.n };
}

/** 生成画面の入力がまだ一度も保存されていないか（初めて開いたとき）。 */
export function isFirstGenerate(store: Storage | null = storage()): boolean {
  try {
    return store?.getItem(FORM_STORAGE_KEY) == null;
  } catch {
    return false;
  }
}
