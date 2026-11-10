import { describe, expect, it } from "vitest";
import { requestDeleteText } from "./ConfirmDelete";

describe("requestDeleteText", () => {
  it("画像の数・お気に入りの数・元に戻せないことを書く", () => {
    const t = requestDeleteText(3, 1);
    expect(t).toContain("画像 3 枚（ファイルも）");
    expect(t).toContain("お気に入りの 1 枚も消えます");
    expect(t).toContain("元に戻せません");
  });

  it("画像の無いリクエスト（説明・翻訳）とお気に入りなし", () => {
    const t = requestDeleteText(0, 0);
    expect(t).toContain("説明文・訳文");
    expect(t).not.toContain("お気に入り");
  });
});
