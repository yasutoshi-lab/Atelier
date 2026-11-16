import { describe, expect, it } from "vitest";
import {
  buildEditBody,
  buildEditPrompt,
  DEFAULT_EDIT_FORM,
  EDIT_STORAGE_KEY,
  loadEditForm,
  MARK_SUFFIX,
  needsMarkHint,
  saveEditForm,
  validateEdit,
} from "./prompt";

describe("circled の注意", () => {
  it("印のときに、指示が印の場所を指していなければ注意を出す", () => {
    expect(needsMarkHint("mark", "Change the umbrella to a red umbrella.")).toBe(true);
    expect(needsMarkHint("mark", "傘を赤い傘に変えてください。")).toBe(true);
  });

  it("circle / circled（大文字小文字は問わない）か、印・囲むで指していれば出さない", () => {
    expect(needsMarkHint("mark", "Change the circled umbrella to a red umbrella.")).toBe(false);
    expect(needsMarkHint("mark", "Replace the object inside the red CIRCLE with a cat.")).toBe(false);
    expect(needsMarkHint("mark", "印で囲んだ傘を赤い傘に変えてください。")).toBe(false);
    expect(needsMarkHint("mark", "丸で囲んだ傘を赤くして")).toBe(false);
  });

  it("全体のとき・指示が空のときは出さない", () => {
    expect(needsMarkHint("whole", "Change the umbrella to red.")).toBe(false);
    expect(needsMarkHint("mark", "   ")).toBe(false);
  });
});

describe("送るプロンプトと本文", () => {
  it("印なら指示の後ろに定型文（qwen_image_core.build_prompt と同じ）", () => {
    expect(buildEditPrompt("mark", "  Change the circled mug to red. ")).toBe(`Change the circled mug to red. ${MARK_SUFFIX}`);
    expect(buildEditPrompt("whole", " Make it night. ")).toBe("Make it night.");
  });

  it("multipart の本文（印は mark.png。全体なら印を送らない）", () => {
    const mark = new Blob(["png"], { type: "image/png" });
    const fd = buildEditBody({ sourceId: "img-1", method: "mark", instruction: " the circled cup ", instructionJa: "印のカップ", mark });
    expect(fd.get("source_image_id")).toBe("img-1");
    expect(fd.get("method")).toBe("mark");
    expect(fd.get("instruction")).toBe("the circled cup");
    expect(fd.get("instruction_ja")).toBe("印のカップ");
    expect((fd.get("mark") as File).name).toBe("mark.png");
    const whole = buildEditBody({ sourceId: "img-1", method: "whole", instruction: "x", mark });
    expect(whole.has("mark")).toBe(false);
    expect(whole.has("instruction_ja")).toBe(false);
  });

  it("送る前に調べる", () => {
    expect(validateEdit({ sourceId: null, method: "mark", instruction: "", marked: false })).toEqual({
      source: expect.any(String),
      instruction: expect.any(String),
      mark: expect.any(String),
    });
    expect(validateEdit({ sourceId: "a", method: "whole", instruction: "x", marked: false })).toEqual({});
    expect(validateEdit({ sourceId: "a", method: "mark", instruction: "x", marked: true })).toEqual({});
  });

  it("指示と方法を保存して戻す（壊れた値は既定）", () => {
    const store = new Map<string, string>();
    const s = { getItem: (k: string) => store.get(k) ?? null, setItem: (k: string, v: string) => void store.set(k, v) } as Storage;
    saveEditForm({ method: "whole", instruction: "abc", undoInstruction: null, instructionJa: "あ" }, s);
    expect(loadEditForm(s)).toEqual({ method: "whole", instruction: "abc", undoInstruction: null, instructionJa: "あ" });
    store.set(EDIT_STORAGE_KEY, "{broken");
    expect(loadEditForm(s)).toEqual(DEFAULT_EDIT_FORM);
  });
});

describe("buildEditPrompt（MiniMax-H3-Image。#92）", () => {
  it("指示の前に Edit <Picture 1>. を置く", () => {
    expect(buildEditPrompt("whole", "Make it snowy.", "minimax")).toBe("Edit <Picture 1>. Make it snowy.");
    expect(buildEditPrompt("mark", "Change the circled mug to red.", "minimax")).toBe(
      "Edit <Picture 1>. Change the circled mug to red. Remove the red circle. Keep everything else unchanged.",
    );
    expect(buildEditPrompt("whole", "  ", "minimax")).toBe("");
    expect(buildEditPrompt("whole", "Make it snowy.")).toBe("Make it snowy.");
  });
});
