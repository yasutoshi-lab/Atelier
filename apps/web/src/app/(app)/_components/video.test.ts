import { describe, expect, it } from "vitest";
import { availableItems, RAIL_ITEMS, TAB_ITEMS } from "@/components/shell/nav";
import { buildVideoBody, validateVideoForm, type VideoForm } from "./VideoScreen";

const base: VideoForm = {
  prompt: " a cat walks on the beach ",
  seconds: 6,
  aspect: "auto",
  resolution: "480p",
  seed: "",
  firstFrame: null,
  currentJobId: null,
};

describe("動画の画面（#160）", () => {
  it("向きが auto なら送らず、先頭のフレームは id で送る", () => {
    const fd = buildVideoBody({ ...base, firstFrame: { id: "img-1", width: 10, height: 10 } });
    expect(fd.get("prompt")).toBe("a cat walks on the beach");
    expect(fd.get("seconds")).toBe("6");
    expect(fd.get("resolution")).toBe("480p");
    expect(fd.has("aspect")).toBe(false);
    expect(fd.has("seed")).toBe(false);
    expect(fd.get("first_frame_id")).toBe("img-1");
  });

  it("向き・シードを指定すれば送る", () => {
    const fd = buildVideoBody({ ...base, aspect: "9:16", seed: "42" });
    expect(fd.get("aspect")).toBe("9:16");
    expect(fd.get("seed")).toBe("42");
    expect(fd.has("first_frame_id")).toBe(false);
  });

  it("プロンプトが空・シードが整数でなければ止める", () => {
    expect(validateVideoForm({ ...base, prompt: "  " }).prompt).toBeTruthy();
    expect(validateVideoForm({ ...base, seed: "1.5" }).seed).toBeTruthy();
    expect(validateVideoForm(base)).toEqual({});
  });

  it("動画のモデルでは編集・説明の画面を出さない", () => {
    const rail = availableItems(RAIL_ITEMS, false, true).map((i) => i.href);
    expect(rail).toEqual(["/", "/jobs", "/library"]);
    const tabs = availableItems(TAB_ITEMS, false, true).map((i) => i.href);
    expect(tabs).not.toContain("/edit");
    // 画像のモデルはそのまま
    expect(availableItems(RAIL_ITEMS, true).map((i) => i.href)).toContain("/edit");
  });
});
