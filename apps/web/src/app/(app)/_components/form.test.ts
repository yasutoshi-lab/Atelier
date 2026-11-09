import { describe, expect, it } from "vitest";
import { DEFAULT_FORM } from "@/lib/persist";
import { autoSize, buildGenerateBody, hasJapanese, ratioLabel, resolveSize, validateForm } from "./form";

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
