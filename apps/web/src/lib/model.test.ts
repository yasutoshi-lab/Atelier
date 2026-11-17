import { describe, expect, it } from "vitest";
import { capabilitiesOf, QWEN_CAPABILITIES, refName } from "./model";
import type { ModelCapabilities, ServerStatus } from "./types";

const H3: ModelCapabilities = {
  ...QWEN_CAPABILITIES,
  model_type: "minimax",
  name: "MiniMax-H3-Image",
  served_model: "MiniMaxAI/MiniMax-H3-Image",
  text_generation: false,
  negative_prompt: false,
  adjustable_sampling: false,
  ref_style: "picture",
};

describe("model", () => {
  it("参考画像の呼び方は、Qwen は the first image、MiniMax-H3-Image は <Picture 1>", () => {
    expect(refName(0, "ordinal")).toBe("the first image");
    expect(refName(3, "ordinal")).toBe("the fourth image");
    expect(refName(0, "picture")).toBe("<Picture 1>");
    expect(refName(3, "picture")).toBe("<Picture 4>");
  });

  it("状態が読めるまでは Qwen-Image-2.1 とみなす", () => {
    expect(capabilitiesOf(undefined)).toBe(QWEN_CAPABILITIES);
    expect(capabilitiesOf({ capabilities: H3 } as ServerStatus)).toBe(H3);
  });
});

