import { describe, expect, it } from "vitest";
import {
  buildImagesQuery,
  buildRequestsQuery,
  DEFAULT_FILTERS,
  filtersFromSearch,
  filtersToSearch,
  groupByDay,
  hasFilters,
  localDayStart,
  periodLabel,
} from "./query";

function params(url: string) {
  const u = new URL(url, "http://x");
  expect(u.pathname).toBe("/api/images");
  return Object.fromEntries(u.searchParams);
}

describe("ライブラリのクエリ", () => {
  it("既定は件数だけ", () => {
    expect(params(buildImagesQuery(DEFAULT_FILTERS))).toEqual({ limit: "48" });
  });

  it("検索（日本語・英語）・種類・サイズ・お気に入り・カーソル", () => {
    const q = params(
      buildImagesQuery({ ...DEFAULT_FILTERS, q: "  雨の路地 alley ", kind: "edited", size: "896x1152", favorite: true }, "c-1", 20),
    );
    expect(q).toEqual({ q: "雨の路地 alley", kind: "edited", size: "896x1152", favorite: "true", limit: "20", cursor: "c-1" });
    expect(buildImagesQuery({ ...DEFAULT_FILTERS, q: "雨" })).toContain("q=%E9%9B%A8");
  });

  it("期間は端末の日付の 0 時から、to はその日を含む（翌日の 0 時まで）", () => {
    const q = params(buildImagesQuery({ ...DEFAULT_FILTERS, from: "2026-11-01", to: "2026-11-09" }));
    expect(q.from).toBe(new Date(2026, 10, 1).toISOString());
    expect(q.to).toBe(new Date(2026, 10, 10).toISOString());
    expect(localDayStart("2026-12-31", 1)).toBe(new Date(2027, 0, 1).toISOString());
  });

  it("読めない値は送らない", () => {
    expect(params(buildImagesQuery({ ...DEFAULT_FILTERS, from: "11/01", size: "big", q: "   " }))).toEqual({ limit: "48" });
  });

  it("URL との行き来", () => {
    const f = { ...DEFAULT_FILTERS, q: "傘", kind: "generated" as const, from: "2026-11-01", size: "1024x1024", favorite: true };
    const s = filtersToSearch(f, "img-9");
    const back = new URLSearchParams(s);
    expect(back.get("image")).toBe("img-9");
    expect(filtersFromSearch(back)).toEqual(f);
    expect(filtersToSearch(DEFAULT_FILTERS)).toBe("");
    expect(filtersFromSearch(new URLSearchParams("kind=nope&from=x&favorite=0"))).toEqual(DEFAULT_FILTERS);
    expect(hasFilters(DEFAULT_FILTERS)).toBe(false);
    expect(hasFilters(f)).toBe(true);
  });

  it("リクエストの表示: 一覧は /api/images/requests、開いたフォルダは job_id で絞る", () => {
    const job = "0b0f6c1e-3a1c-4f43-9a3a-6f6f2f0f4a11";
    const f = { ...DEFAULT_FILTERS, view: "requests" as const, favorite: true };
    const list = new URL(buildRequestsQuery(f), "http://x");
    expect(list.pathname).toBe("/api/images/requests");
    expect(Object.fromEntries(list.searchParams)).toEqual({ favorite: "true", limit: "48" });
    expect(params(buildImagesQuery({ ...f, job }))).toEqual({ favorite: "true", job_id: job, limit: "48" });
    // 画像の表示では job を使わない
    expect(params(buildImagesQuery({ ...DEFAULT_FILTERS, job }))).toEqual({ limit: "48" });

    const s = filtersToSearch({ ...f, job }, "img-1");
    const back = new URLSearchParams(s);
    expect(back.get("view")).toBe("requests");
    expect(back.get("job")).toBe(job);
    expect(filtersFromSearch(back)).toEqual({ ...f, job });
    // 読めない job・画像の表示の job は捨てる
    expect(filtersFromSearch(new URLSearchParams("view=requests&job=x")).job).toBe("");
    expect(filtersFromSearch(new URLSearchParams(`job=${job}`))).toEqual(DEFAULT_FILTERS);
    // 表示の切り替えは絞り込みに数えない
    expect(hasFilters({ ...DEFAULT_FILTERS, view: "requests", job })).toBe(false);
  });

  it("期間のチップ", () => {
    expect(periodLabel({ from: "", to: "" })).toBe("期間");
    expect(periodLabel({ from: "2026-11-01", to: "2026-11-09" })).toBe("期間 · 11/01–11/09");
  });

  it("日ごとにまとめる（今日・昨日・それより前）", () => {
    const now = new Date(2026, 10, 10, 12);
    const at = (d: number, h: number) => new Date(2026, 10, d, h).toISOString();
    const groups = groupByDay(
      [{ created_at: at(10, 9) }, { created_at: at(10, 1) }, { created_at: at(9, 23) }, { created_at: at(7, 8) }, { created_at: "" }],
      now,
    );
    expect(groups.map((g) => [g.label, g.items.length])).toEqual([
      ["今日", 2],
      ["昨日", 1],
      [new Intl.DateTimeFormat("ja-JP", { month: "long", day: "numeric", weekday: "short" }).format(new Date(2026, 10, 7)), 1],
      ["日付なし", 1],
    ]);
  });
});
