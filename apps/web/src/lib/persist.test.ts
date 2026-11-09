import "fake-indexeddb/auto";
import { beforeEach, describe, expect, it } from "vitest";
import {
  addRecent,
  DEFAULT_FORM,
  deleteRefImage,
  FORM_STORAGE_KEY,
  getRefImages,
  loadForm,
  loadRecent,
  pruneRefImages,
  putRefImage,
  RECENT_LIMIT,
  resetDbForTest,
  sanitizeForm,
  saveForm,
  type RecentImage,
} from "./persist";

function recent(id: string): RecentImage {
  return { id, jobId: "j", seed: 1, width: 16, height: 16, prompt: "p" };
}

describe("入力の保持（localStorage）", () => {
  beforeEach(() => localStorage.clear());

  it("保存した値を読み直せる", () => {
    const form = { ...DEFAULT_FORM, prompt: "雨上がりの路地裏", n: 2, aspect: "3:4" as const, seed: "42", refIds: ["a", "b"] };
    saveForm(form);
    expect(loadForm()).toEqual(form);
  });

  it("何も無ければ既定値", () => {
    expect(loadForm()).toEqual(DEFAULT_FORM);
  });

  it("壊れた JSON は既定値に戻す", () => {
    localStorage.setItem(FORM_STORAGE_KEY, "{oops");
    expect(loadForm()).toEqual(DEFAULT_FORM);
  });

  it("型の合わない項目だけ既定に戻し、参考画像は 4 枚までにする", () => {
    const form = sanitizeForm({ prompt: 1, n: 9, aspect: "2:1", seed: "7", refIds: ["a", 2, "b", "c", "d", "e"] });
    expect(form.prompt).toBe("");
    expect(form.n).toBe(1);
    expect(form.aspect).toBe("ref");
    expect(form.seed).toBe("7");
    expect(form.refIds).toEqual(["a", "b", "c", "d"]);
  });

  it("幅・高さ・5 枚以上の枚数も保つ（文字列でなければ空）", () => {
    saveForm({ ...DEFAULT_FORM, width: "1536", height: "640", count: "8" });
    expect(loadForm()).toMatchObject({ width: "1536", height: "640", count: "8" });
    expect(sanitizeForm({ width: 1536, height: null, count: 8 })).toMatchObject({ width: "", height: "", count: "" });
  });

  it("localStorage が使えなくても投げない", () => {
    const broken = {
      getItem: () => {
        throw new Error("denied");
      },
      setItem: () => {
        throw new Error("quota");
      },
    } as unknown as Storage;
    expect(loadForm(broken)).toEqual(DEFAULT_FORM);
    expect(() => saveForm(DEFAULT_FORM, broken)).not.toThrow();
  });

  it("最近の画像は新しい順で、同じ id は 1 つにまとめ、上限で切る", () => {
    addRecent([recent("a"), recent("b")]);
    const next = addRecent([recent("c"), recent("a")]);
    expect(next.map((r) => r.id)).toEqual(["c", "a", "b"]);
    expect(loadRecent().map((r) => r.id)).toEqual(["c", "a", "b"]);
    addRecent(Array.from({ length: RECENT_LIMIT + 5 }, (_, i) => recent(`x${i}`)));
    expect(loadRecent()).toHaveLength(RECENT_LIMIT);
  });
});

describe("参考画像の実体（IndexedDB）", () => {
  beforeEach(async () => {
    resetDbForTest();
    await pruneRefImages([]);
  });

  const blob = (text: string) => new Blob([text], { type: "image/png" });

  it("渡した id の順に読み、無いものは飛ばす", async () => {
    await putRefImage({ id: "a", blob: blob("A"), name: "a.png", width: 10, height: 20 });
    await putRefImage({ id: "b", blob: blob("B"), name: "b.png", width: null, height: null });
    const got = await getRefImages(["b", "missing", "a"]);
    expect(got.map((r) => r.id)).toEqual(["b", "a"]);
    expect(got[1]).toMatchObject({ name: "a.png", width: 10, height: 20 });
    // jsdom の Blob は fake-indexeddb の structuredClone で中身まで写らないので、有無だけ見る（実際のブラウザでは写る）
    expect(got[1].blob).toBeDefined();
  });

  it("消す・並びから外れたものを掃除する", async () => {
    await putRefImage({ id: "a", blob: blob("A"), name: "a.png", width: 1, height: 1 });
    await putRefImage({ id: "b", blob: blob("B"), name: "b.png", width: 1, height: 1 });
    await putRefImage({ id: "c", blob: blob("C"), name: "c.png", width: 1, height: 1 });
    await deleteRefImage("a");
    await pruneRefImages(["c"]);
    expect((await getRefImages(["a", "b", "c"])).map((r) => r.id)).toEqual(["c"]);
  });
});
