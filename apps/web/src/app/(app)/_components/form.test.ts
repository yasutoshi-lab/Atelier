import { describe, expect, it } from "vitest";
import { QWEN_CAPABILITIES } from "@/lib/model";
import { DEFAULT_FORM } from "@/lib/persist";
import {
  autoSize,
  buildGenerateBody,
  customSize,
  effectiveCount,
  fieldsFromParams,
  hasJapanese,
  ratioLabel,
  resolveSize,
  validateForm,
} from "./form";

const form = (patch = {}) => ({ ...DEFAULT_FORM, prompt: "a cat", ...patch });

describe("validateForm", () => {
  it("正しい入力は誤りなし（空のシード・steps・cfg は既定に任せる）", () => {
    expect(validateForm(form(), 0)).toEqual({});
    expect(validateForm(form({ seed: "0", steps: "8", cfg: "1.0" }), 4)).toEqual({});
  });

  it("空のプロンプトは送れない（空白だけも）", () => {
    expect(validateForm(form({ prompt: "  \n " }), 0).prompt).toBeTruthy();
  });

  it.each([
    ["seed", { seed: "-1" }],
    ["seed", { seed: "1.5" }],
    ["seed", { seed: "2147483648" }],
    ["steps", { steps: "0" }],
    ["steps", { steps: "101" }],
    ["cfg", { cfg: "0.5" }],
    ["cfg", { cfg: "abc" }],
    ["cfg", { cfg: "21" }],
  ])("%s の範囲外 %j", (key, patch) => {
    expect(validateForm(form(patch), 0)).toHaveProperty(key);
  });

  it("参考画像は 4 枚まで", () => {
    expect(validateForm(form(), 5).refs).toBeTruthy();
  });
});

describe("サイズ", () => {
  it("参考画像に合わせる: 最後の 1 枚の縦横比で約 1024²・32 の倍数（qwen_image_core.auto_size と同じ）", () => {
    expect(autoSize({ width: 1200, height: 1600 })).toEqual([896, 1184]);
    expect(autoSize({ width: 1000, height: 1000 })).toEqual([1024, 1024]);
    expect(autoSize({ width: 1920, height: 1080 })).toEqual([1376, 768]);
    expect(autoSize({ width: null, height: null })).toBeNull();
  });

  it("resolveSize: プリセット・参考画像なし・画素の読めない画像", () => {
    expect(resolveSize("3:4", []).size).toBe("896x1152");
    expect(resolveSize("ref", []).size).toBe("1024x1024");
    expect(resolveSize("ref", [{ width: 10, height: 10 }, { width: 1200, height: 1600 }]).size).toBe("896x1184");
    expect(resolveSize("ref", [{ width: null, height: null }])).toEqual({ size: "auto", dims: null });
  });

  it("ratioLabel", () => {
    expect(ratioLabel(1200, 1600)).toBe("3:4");
    expect(ratioLabel(1920, 1080)).toBe("16:9");
    expect(ratioLabel(null, 10)).toBeNull();
  });
});

describe("buildGenerateBody", () => {
  it("決めた欄だけ送り、参考画像は ref_images[] に順番どおり入れる", () => {
    const fd = buildGenerateBody(
      form({ prompt: " rainy alley ", promptJa: "雨の路地", n: 2, seed: "42", negative: "" }),
      "896x1184",
      [
        { blob: new Blob(["1"], { type: "image/png" }), name: "first.png" },
        { blob: new Blob(["2"], { type: "image/png" }), name: "second.png" },
      ],
    );
    expect(fd.get("prompt")).toBe("rainy alley");
    expect(fd.get("prompt_ja")).toBe("雨の路地");
    expect(fd.get("size")).toBe("896x1184");
    expect(fd.get("n")).toBe("2");
    expect(fd.get("seed")).toBe("42");
    expect(fd.has("steps")).toBe(false);
    expect(fd.has("cfg_scale")).toBe(false);
    expect(fd.has("negative_prompt")).toBe(false);
    expect((fd.getAll("ref_images[]") as File[]).map((f) => f.name)).toEqual(["first.png", "second.png"]);
  });
});

it("hasJapanese", () => {
  expect(hasJapanese("雨上がり")).toBe(true);
  expect(hasJapanese("rain")).toBe(false);
});

describe("幅・高さの直接入力と、5 枚以上の枚数（ui-requirements 5.1）", () => {
  it("32 の倍数で 32〜4096。片方だけは誤り", () => {
    expect(validateForm(form({ width: "1536", height: "640" }), 0)).toEqual({});
    expect(validateForm(form({ width: "4096", height: "32" }), 0)).toEqual({});
    expect(validateForm(form({ width: "1000", height: "640" }), 0).width).toMatch(/32 の倍数.*992/);
    expect(validateForm(form({ width: "4128", height: "640" }), 0).width).toMatch(/4096/);
    expect(validateForm(form({ width: "0", height: "640" }), 0).width).toBeTruthy();
    expect(validateForm(form({ width: "1024", height: "" }), 0)).toEqual({ height: "幅と高さの両方を入れてください。" });
    expect(validateForm(form({ width: "", height: " " }), 0)).toEqual({});
  });

  it("直接入れた大きさはプリセット・参考に合わせるより優先する", () => {
    const custom = customSize(form({ aspect: "16:9", width: "1536", height: "640" }));
    expect(custom).toEqual([1536, 640]);
    expect(resolveSize("16:9", [], custom)).toEqual({ size: "1536x640", dims: [1536, 640] });
    expect(resolveSize("ref", [{ width: 800, height: 600 }], custom).size).toBe("1536x640");
    expect(customSize(form({ width: "1000", height: "640" }))).toBeNull();
    expect(resolveSize("16:9", [], null).size).toBe("1344x768");
  });

  it("枚数は 1〜100。入れていれば 1〜4 の選択より優先して送る", () => {
    expect(validateForm(form({ count: "100" }), 0)).toEqual({});
    expect(validateForm(form({ count: "101" }), 0).count).toMatch(/1〜100/);
    expect(validateForm(form({ count: "2.5" }), 0).count).toBeTruthy();
    expect(effectiveCount({ n: 2, count: "" })).toBe(2);
    expect(effectiveCount({ n: 2, count: "8" })).toBe(8);
    expect(effectiveCount({ n: 2, count: "101" })).toBe(2);
    expect(buildGenerateBody(form({ n: 3, count: "12" }), "1024x1024", []).get("n")).toBe("12");
  });

  it("ジョブの条件を欄に戻す: プリセットの大きさはプリセット、ほかは直接入力、5 枚以上は数値入力", () => {
    expect(fieldsFromParams("896x1152", 2)).toEqual({ aspect: "3:4", width: "", height: "", n: 2, count: "" });
    expect(fieldsFromParams("1536x640", 8)).toEqual({ aspect: "ref", width: "1536", height: "640", n: 1, count: "8" });
    expect(fieldsFromParams("auto", 1)).toEqual({ aspect: "ref", width: "", height: "", n: 1, count: "" });
    expect(fieldsFromParams(undefined, 999).count).toBe("100");
  });
});

const H3 = { ...QWEN_CAPABILITIES, adjustable_sampling: false, negative_prompt: false };

describe("MiniMax-H3-Image（#92）", () => {
  it("ステップ数・CFG・ネガティブプロンプトは送らず、調べもしない", () => {
    const f = form({ steps: "abc", cfg: "9.0", negative: "blurry" });
    expect(validateForm(f, 0, H3)).toEqual({});
    const fd = buildGenerateBody(f, "1024x1024", [], H3);
    expect(fd.get("steps")).toBeNull();
    expect(fd.get("cfg_scale")).toBeNull();
    expect(fd.get("negative_prompt")).toBeNull();
    // Qwen では送る
    const q = buildGenerateBody(form({ steps: "8", cfg: "1.0", negative: "blurry" }), "1024x1024", []);
    expect([q.get("steps"), q.get("cfg_scale"), q.get("negative_prompt")]).toEqual(["8", "1.0", "blurry"]);
  });
});
