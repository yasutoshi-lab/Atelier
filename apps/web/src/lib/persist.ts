// 生成画面の入力の保持（ui-requirements 5.1 節「入力の保持」、app-architecture.md 4.1 節）。
//
// - プロンプトと条件・参考画像の並び（id の列）・いま見ているジョブは localStorage
//   （再読み込みやログインのし直しでも戻す）
// - 参考画像の実体（Blob）は IndexedDB（localStorage は 5 MB で足りない）
// - どちらも使えない環境（プライベートモードなど）では黙って何もしない

export const FORM_STORAGE_KEY = "atelier:generate:v1";
export const RECENT_STORAGE_KEY = "atelier:generate:recent:v1";
export const RECENT_LIMIT = 24;

export const ASPECTS = ["ref", "1:1", "4:3", "3:4", "16:9", "9:16"] as const;
export type Aspect = (typeof ASPECTS)[number];

export type GenerateFormState = {
  prompt: string;
  /** 翻訳で置き換える前の文（「戻す」で戻す）。置き換えていなければ null */
  undoPrompt: string | null;
  /** 日本語 → 英語で置き換えたときの元の日本語（Backend の prompt_ja に送る） */
  promptJa: string | null;
  aspect: Aspect;
  /** 幅・高さの直接入力（32 の倍数）。どちらかが空でなければ縦横比のプリセットより優先する */
  width: string;
  height: string;
  n: number;
  /** 5 枚以上の数値入力（詳細）。空でなければ n（1〜4 の選択）より優先する */
  count: string;
  /** 空ならランダム */
  seed: string;
  /** 空ならサーバーの推奨値 */
  steps: string;
  cfg: string;
  negative: string;
  /** 参考画像の id（IndexedDB のキー）。渡す順 */
  refIds: string[];
  /** 結果の欄に出しているジョブ */
  currentJobId: string | null;
};

export const DEFAULT_FORM: GenerateFormState = {
  prompt: "",
  undoPrompt: null,
  promptJa: null,
  aspect: "ref",
  width: "",
  height: "",
  n: 1,
  count: "",
  seed: "",
  steps: "",
  cfg: "",
  negative: "",
  refIds: [],
  currentJobId: null,
};

function storage(): Storage | null {
  try {
    return typeof window === "undefined" ? null : window.localStorage;
  } catch {
    return null;
  }
}

const str = (v: unknown, d: string) => (typeof v === "string" ? v : d);
const strOrNull = (v: unknown) => (typeof v === "string" ? v : null);

/** 保存した値を読み、型の合わない項目は既定に戻す。 */
export function sanitizeForm(raw: unknown): GenerateFormState {
  if (typeof raw !== "object" || raw === null) return { ...DEFAULT_FORM };
  const r = raw as Record<string, unknown>;
  const n = typeof r.n === "number" && Number.isInteger(r.n) && r.n >= 1 && r.n <= 4 ? r.n : DEFAULT_FORM.n;
  return {
    prompt: str(r.prompt, ""),
    undoPrompt: strOrNull(r.undoPrompt),
    promptJa: strOrNull(r.promptJa),
    aspect: ASPECTS.includes(r.aspect as Aspect) ? (r.aspect as Aspect) : DEFAULT_FORM.aspect,
    width: str(r.width, ""),
    height: str(r.height, ""),
    n,
    count: str(r.count, ""),
    seed: str(r.seed, ""),
    steps: str(r.steps, ""),
    cfg: str(r.cfg, ""),
    negative: str(r.negative, ""),
    refIds: Array.isArray(r.refIds) ? r.refIds.filter((v): v is string => typeof v === "string").slice(0, 4) : [],
    currentJobId: strOrNull(r.currentJobId),
  };
}

export function loadForm(store: Storage | null = storage()): GenerateFormState {
  try {
    const text = store?.getItem(FORM_STORAGE_KEY);
    return sanitizeForm(text ? JSON.parse(text) : null);
  } catch {
    return { ...DEFAULT_FORM };
  }
}

export function saveForm(form: GenerateFormState, store: Storage | null = storage()): void {
  try {
    store?.setItem(FORM_STORAGE_KEY, JSON.stringify(form));
  } catch {
    // 容量切れ・無効化。入力は画面に残っているので黙る
  }
}

// ── この画面の結果（最近の画像） ──

export type RecentImage = {
  id: string;
  jobId: string;
  seed: number | null;
  width: number | null;
  height: number | null;
  prompt: string;
};

export function loadRecent(store: Storage | null = storage()): RecentImage[] {
  try {
    const v = JSON.parse(store?.getItem(RECENT_STORAGE_KEY) ?? "[]");
    return Array.isArray(v) ? v.filter((x) => x && typeof x.id === "string").slice(0, RECENT_LIMIT) : [];
  } catch {
    return [];
  }
}

/** 新しい画像を前に足す（同じ id は 1 つにまとめる）。 */
export function addRecent(images: RecentImage[], store: Storage | null = storage()): RecentImage[] {
  const ids = new Set(images.map((i) => i.id));
  const next = [...images, ...loadRecent(store).filter((i) => !ids.has(i.id))].slice(0, RECENT_LIMIT);
  try {
    store?.setItem(RECENT_STORAGE_KEY, JSON.stringify(next));
  } catch {
    // 黙る
  }
  return next;
}

// ── 参考画像の実体（IndexedDB） ──

export const IDB_NAME = "atelier";
export const IDB_STORE = "ref-images";

export type StoredRefImage = {
  id: string;
  blob: Blob;
  name: string;
  /** 画素の幅と高さ（読めなかったときは null。HEIC など） */
  width: number | null;
  height: number | null;
};

function idb(): IDBFactory | null {
  try {
    return typeof indexedDB === "undefined" ? null : indexedDB;
  } catch {
    return null;
  }
}

let dbPromise: Promise<IDBDatabase> | null = null;

function openDb(): Promise<IDBDatabase> {
  const factory = idb();
  if (!factory) return Promise.reject(new Error("IndexedDB is not available"));
  dbPromise ??= new Promise<IDBDatabase>((resolve, reject) => {
    const req = factory.open(IDB_NAME, 1);
    req.onupgradeneeded = () => {
      if (!req.result.objectStoreNames.contains(IDB_STORE)) {
        req.result.createObjectStore(IDB_STORE, { keyPath: "id" });
      }
    };
    req.onsuccess = () => resolve(req.result);
    req.onerror = () => reject(req.error);
  }).catch((e) => {
    dbPromise = null;
    throw e;
  });
  return dbPromise;
}

/** テスト用: 開いた接続を捨てる */
export function resetDbForTest(): void {
  dbPromise = null;
}

function tx<T>(mode: IDBTransactionMode, run: (store: IDBObjectStore) => IDBRequest<T> | void): Promise<T | undefined> {
  return openDb().then(
    (db) =>
      new Promise<T | undefined>((resolve, reject) => {
        const t = db.transaction(IDB_STORE, mode);
        const req = run(t.objectStore(IDB_STORE));
        t.oncomplete = () => resolve(req ? req.result : undefined);
        t.onerror = () => reject(t.error);
        t.onabort = () => reject(t.error);
      }),
  );
}

export async function putRefImage(image: StoredRefImage): Promise<void> {
  try {
    await tx("readwrite", (s) => s.put(image));
  } catch {
    // 保存できなくても画面の上では使える
  }
}

export async function deleteRefImage(id: string): Promise<void> {
  try {
    await tx("readwrite", (s) => s.delete(id));
  } catch {
    // 黙る
  }
}

/** ids の順に読む。無いものは飛ばす。 */
export async function getRefImages(ids: readonly string[]): Promise<StoredRefImage[]> {
  if (ids.length === 0) return [];
  try {
    const all = (await tx<StoredRefImage[]>("readonly", (s) => s.getAll() as IDBRequest<StoredRefImage[]>)) ?? [];
    const byId = new Map(all.map((r) => [r.id, r]));
    return ids.map((id) => byId.get(id)).filter((r): r is StoredRefImage => !!r);
  } catch {
    return [];
  }
}

/** keep に無いものを消す（並びから外れた残りを掃除する）。 */
export async function pruneRefImages(keep: readonly string[]): Promise<void> {
  try {
    const keys = ((await tx<IDBValidKey[]>("readonly", (s) => s.getAllKeys())) ?? []) as string[];
    const keepSet = new Set(keep);
    const drop = keys.filter((k) => !keepSet.has(k));
    if (drop.length) await tx("readwrite", (s) => void drop.forEach((k) => s.delete(k)));
  } catch {
    // 黙る
  }
}
