// ライブラリの絞り込み → GET /api/images（と /api/images/requests）のクエリ、URL の ?q=&kind=… との行き来、
// 日ごとのまとめ。表示は「画像」（1 枚ずつ）と「リクエスト」（同じジョブの画像を 1 つのフォルダ）の 2 つ。
// 画面の部品から切り離して、単体テストで確かめる（library.test.ts）。

import type { LibraryListItem } from "@/lib/types";

export const IMAGES_URL = "/api/images";
export const REQUESTS_URL = "/api/images/requests";
export const PAGE_SIZE = 48;

export const KINDS = ["all", "generated", "edited", "video"] as const;
export type LibraryKind = (typeof KINDS)[number];

export const VIEWS = ["images", "requests"] as const;
export type LibraryView = (typeof VIEWS)[number];

export type LibraryFilters = {
  /** プロンプトの検索（日本語・英語。Backend が prompt と prompt_ja を部分一致で探す） */
  q: string;
  kind: LibraryKind;
  /** YYYY-MM-DD（その日を含む）。空なら指定しない */
  from: string;
  to: string;
  /** "1024x1024" のような幅x高さ。空なら指定しない */
  size: string;
  favorite: boolean;
  /** 表示: 画像（1 枚ずつ）かリクエスト（フォルダ） */
  view: LibraryView;
  /** リクエストの表示で開いているフォルダ（ジョブの id）。空なら一覧 */
  job: string;
};

export const DEFAULT_FILTERS: LibraryFilters = {
  q: "",
  kind: "all",
  from: "",
  to: "",
  size: "",
  favorite: false,
  view: "images",
  job: "",
};

/** 絞り込みのサイズの選択肢（生成の縦横比のプリセットと同じ値） */
export const SIZE_OPTIONS: Array<{ value: string; label: string }> = [
  { value: "1024x1024", label: "1:1 · 1024×1024" },
  { value: "1152x896", label: "4:3 · 1152×896" },
  { value: "896x1152", label: "3:4 · 896×1152" },
  { value: "1344x768", label: "16:9 · 1344×768" },
  { value: "768x1344", label: "9:16 · 768×1344" },
];

const DATE = /^\d{4}-\d{2}-\d{2}$/;
const SIZE = /^\d+x\d+$/;
const UUID = /^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$/i;

/**
 * 端末の時刻での日付（YYYY-MM-DD）の始まり＋days 日を ISO 8601（UTC）にする。Backend は
 * YYYY-MM-DD を UTC の日付として読むので、日本時間の「その日」で絞るために日時で送る。
 */
export function localDayStart(day: string, days = 0): string {
  const [y, m, d] = day.split("-").map(Number);
  return new Date(y, m - 1, d + days).toISOString();
}

/**
 * 絞り込み → GET /api/images の URL（SWR のキー）。既定の項目は付けない。
 * 期間は端末の日付で、from はその日の 0 時から、to はその日を含む（翌日の 0 時より前）。
 */
export function buildImagesQuery(filters: LibraryFilters, cursor?: string | null, limit: number = PAGE_SIZE): string {
  const p = filterParams(filters);
  // フォルダの中身（リクエストの表示で開いたもの）
  if (filters.view === "requests" && UUID.test(filters.job)) p.set("job_id", filters.job);
  p.set("limit", String(limit));
  if (cursor) p.set("cursor", cursor);
  return `${IMAGES_URL}?${p.toString()}`;
}

/** 絞り込み → GET /api/images/requests の URL（リクエストの表示の一覧）。絞り込みは画像の一覧と同じ。 */
export function buildRequestsQuery(filters: LibraryFilters, cursor?: string | null, limit: number = PAGE_SIZE): string {
  const p = filterParams(filters);
  p.set("limit", String(limit));
  if (cursor) p.set("cursor", cursor);
  return `${REQUESTS_URL}?${p.toString()}`;
}

function filterParams(filters: LibraryFilters): URLSearchParams {
  const p = new URLSearchParams();
  const q = filters.q.trim();
  if (q) p.set("q", q);
  if (filters.kind !== "all") p.set("kind", filters.kind);
  if (DATE.test(filters.from)) p.set("from", localDayStart(filters.from));
  if (DATE.test(filters.to)) p.set("to", localDayStart(filters.to, 1));
  if (SIZE.test(filters.size)) p.set("size", filters.size);
  if (filters.favorite) p.set("favorite", "true");
  return p;
}

/** URL の ?q=&kind=&from=&to=&size=&favorite= → 絞り込み（読めない値は既定）。 */
export function filtersFromSearch(search: URLSearchParams | { get(name: string): string | null }): LibraryFilters {
  const kind = search.get("kind");
  const from = search.get("from") ?? "";
  const to = search.get("to") ?? "";
  const size = search.get("size") ?? "";
  const fav = search.get("favorite");
  const view = search.get("view");
  const job = search.get("job") ?? "";
  const isRequests = view === "requests";
  return {
    q: search.get("q") ?? "",
    kind: (KINDS as readonly string[]).includes(kind ?? "") ? (kind as LibraryKind) : "all",
    from: DATE.test(from) ? from : "",
    to: DATE.test(to) ? to : "",
    size: SIZE.test(size) ? size : "",
    favorite: fav === "1" || fav === "true",
    view: isRequests ? "requests" : "images",
    job: isRequests && UUID.test(job) ? job : "",
  };
}

/** 絞り込み（と選んだ画像）→ 画面の URL の search（"?q=…"。何も無ければ ""） */
export function filtersToSearch(filters: LibraryFilters, imageId?: string | null): string {
  const p = new URLSearchParams();
  if (filters.q.trim()) p.set("q", filters.q.trim());
  if (filters.kind !== "all") p.set("kind", filters.kind);
  if (filters.from) p.set("from", filters.from);
  if (filters.to) p.set("to", filters.to);
  if (filters.size) p.set("size", filters.size);
  if (filters.favorite) p.set("favorite", "1");
  if (filters.view === "requests") {
    p.set("view", "requests");
    if (filters.job) p.set("job", filters.job);
  }
  if (imageId) p.set("image", imageId);
  const s = p.toString();
  return s ? `?${s}` : "";
}

export function hasFilters(f: LibraryFilters): boolean {
  return !!(f.q.trim() || f.kind !== "all" || f.from || f.to || f.size || f.favorite);
}

const MD = new Intl.DateTimeFormat("ja-JP", { month: "2-digit", day: "2-digit" });

/** 期間のチップの文字（「期間」「期間 · 11/01–11/09」「期間 · 11/01–」） */
export function periodLabel(f: Pick<LibraryFilters, "from" | "to">): string {
  if (!f.from && !f.to) return "期間";
  const fmt = (d: string) => (d ? MD.format(new Date(`${d}T00:00:00`)) : "");
  return `期間 · ${fmt(f.from)}–${fmt(f.to)}`;
}

function dayKey(d: Date): string {
  return `${d.getFullYear()}-${d.getMonth() + 1}-${d.getDate()}`;
}

const DAY_FMT = new Intl.DateTimeFormat("ja-JP", { month: "long", day: "numeric", weekday: "short" });
const DAY_FMT_YEAR = new Intl.DateTimeFormat("ja-JP", { year: "numeric", month: "long", day: "numeric" });

/** 新しい順の一覧を日ごとにまとめる（「今日」「昨日」「11月8日(日)」）。日付の無いものは最後の組に入れる。 */
export function groupByDay<T extends Pick<LibraryListItem, "created_at">>(
  items: readonly T[],
  now: Date = new Date(),
): Array<{ key: string; label: string; items: T[] }> {
  const today = dayKey(now);
  const y = new Date(now);
  y.setDate(y.getDate() - 1);
  const yesterday = dayKey(y);
  const groups: Array<{ key: string; label: string; items: T[] }> = [];
  for (const item of items) {
    const d = item.created_at ? new Date(item.created_at) : null;
    const valid = d && !Number.isNaN(d.getTime());
    const key = valid ? dayKey(d) : "unknown";
    let g = groups[groups.length - 1];
    if (!g || g.key !== key) {
      const label = !valid
        ? "日付なし"
        : key === today
          ? "今日"
          : key === yesterday
            ? "昨日"
            : d.getFullYear() === now.getFullYear()
              ? DAY_FMT.format(d)
              : DAY_FMT_YEAR.format(d);
      g = { key, label, items: [] };
      groups.push(g);
    }
    g.items.push(item);
  }
  return groups;
}
