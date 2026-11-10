import { describe, expect, it } from "vitest";
import { DEFAULT_DESCRIBE_FORM, DEFAULT_MAX_TOKENS, DESCRIBE_STORAGE_KEY, loadDescribeForm } from "./describe";

function store(value: unknown): Storage {
  const data = new Map([[DESCRIBE_STORAGE_KEY, JSON.stringify(value)]]);
  return { getItem: (k: string) => data.get(k) ?? null } as Storage;
}

describe("説明のフォームの最大トークン数", () => {
  it("既定は 2048", () => {
    expect(DEFAULT_MAX_TOKENS).toBe(2048);
    expect(DEFAULT_DESCRIBE_FORM.maxTokens).toBe("2048");
  });

  it("ブラウザに残った前の既定（512）は 2048 に読み替え、ほかの値はそのまま", () => {
    expect(loadDescribeForm(store({ maxTokens: "512" })).maxTokens).toBe("2048");
    expect(loadDescribeForm(store({ maxTokens: "1024" })).maxTokens).toBe("1024");
    expect(loadDescribeForm(store({})).maxTokens).toBe("2048");
  });
});
