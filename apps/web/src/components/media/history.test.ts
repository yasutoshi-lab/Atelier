import { describe, expect, it } from "vitest";
import type { Job } from "@/lib/types";
import { historyMeta, historyText, historyThumbId, historyUrl } from "./history";

function job(patch: Partial<Job & { source_image_id: string | null }>): Job {
  return {
    id: "j1",
    kind: "generate",
    status: "done",
    params: {},
    ref_image_ids: [],
    progress: { done: 0, total: 0 },
    cancel_requested: false,
    error: null,
    result: null,
    images: [],
    queue: null,
    created_at: "2026-11-10T09:31:00Z",
    started_at: null,
    finished_at: null,
    seconds: null,
    ...patch,
  } as Job;
}

describe("リクエストの履歴", () => {
  it("一覧の URL は種類ごと・20 件ずつ", () => {
    expect(historyUrl("edit")).toBe("/api/jobs?kind=edit&limit=20");
    expect(historyUrl("describe", "c1")).toBe("/api/jobs?kind=describe&limit=20&cursor=c1");
  });

  it("1 行目の文: 生成は元の日本語、編集は指示、説明は説明文（無ければ指示）", () => {
    expect(historyText(job({ params: { prompt: "a cat", prompt_ja: "猫" } }))).toBe("猫");
    expect(historyText(job({ params: { prompt: "a cat" } }))).toBe("a cat");
    expect(historyText(job({ kind: "edit", params: { prompt: "x. Remove…", instruction: "make it red" } }))).toBe("make it red");
    expect(historyText(job({ kind: "describe", params: { prompt: "詳しく" }, result: { text: "猫がいる" } }))).toBe("猫がいる");
    expect(historyText(job({ kind: "describe", params: { prompt: "詳しく" } }))).toBe("詳しく");
  });

  it("縮小版: 結果 → 編集の元画像 → 参考画像", () => {
    const img = { id: "r1" } as Job["images"][number];
    expect(historyThumbId(job({ images: [img], ref_image_ids: ["a"] }))).toBe("r1");
    expect(historyThumbId(job({ source_image_id: "s1", ref_image_ids: ["a"] }))).toBe("s1");
    expect(historyThumbId(job({ ref_image_ids: ["a", "b"] }))).toBe("a");
    expect(historyThumbId(job({}))).toBeNull();
  });

  it("2 行目: 日時と、生成はできた枚数（無ければ頼んだ枚数）", () => {
    const imgs = [{ id: "1" }, { id: "2" }] as Job["images"];
    expect(historyMeta(job({ images: imgs, params: { n: 4 } }))).toMatch(/ · 2 枚$/);
    expect(historyMeta(job({ params: { n: 4 } }))).toMatch(/ · 4 枚$/);
    expect(historyMeta(job({ kind: "describe", ref_image_ids: ["a", "b"] }))).toMatch(/ · 画像 2 枚$/);
    expect(historyMeta(job({ kind: "edit" }))).not.toContain("枚");
  });
});
