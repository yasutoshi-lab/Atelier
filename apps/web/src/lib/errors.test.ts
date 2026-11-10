import { describe, expect, it } from "vitest";
import { ApiError } from "./api";
import { describeError, ERROR_MESSAGES, errorMessage } from "./errors";

describe("errors", () => {
  it("設計で決めた kind にはすべて文言がある", () => {
    for (const kind of [
      "unauthenticated",
      "forbidden",
      "not_found",
      "invalid",
      "vram",
      "timeout",
      "server_stopped",
      "server_restart",
      "unknown",
    ]) {
      expect(errorMessage(kind)).toBe(ERROR_MESSAGES[kind as keyof typeof ERROR_MESSAGES]);
      expect(errorMessage(kind)).not.toMatch(/エラーが発生しました/);
    }
  });

  it("VRAM 不足は直し方まで書く（ui-requirements 6.2 の例文）", () => {
    expect(errorMessage("vram")).toBe("VRAM が足りませんでした。参考画像を減らすか、サイズを小さくしてください。");
  });

  it("知らない kind は unknown の文言", () => {
    expect(errorMessage("something_new")).toBe(ERROR_MESSAGES.unknown);
    expect(errorMessage("toString")).toBe(ERROR_MESSAGES.unknown);
  });

  it("describeError: kind の文言を出し、Backend の message（開発者向け）は出さない", () => {
    expect(describeError(new ApiError(504, "timeout", "upstream"))).toBe(ERROR_MESSAGES.timeout);
    expect(describeError(new ApiError(500, "internal", "サーバーでエラーが起きました"))).toBe(ERROR_MESSAGES.unknown);
    expect(describeError(new Error("bug"))).toBe(ERROR_MESSAGES.unknown);
  });
});
