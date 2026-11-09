import { describe, expect, it } from "vitest";
import { isPublicPath, loginUrl, safeNext } from "./routes";

describe("routes", () => {
  it("ログイン不要の画面", () => {
    expect(isPublicPath("/login")).toBe(true);
    expect(isPublicPath("/invite/abc")).toBe(true);
    expect(isPublicPath("/password/reset/t")).toBe(true);
    expect(isPublicPath("/")).toBe(false);
    expect(isPublicPath("/loginx")).toBe(false);
    expect(isPublicPath("/library")).toBe(false);
  });

  it("next は自分のオリジンのパスだけ", () => {
    expect(safeNext("/jobs?x=1")).toBe("/jobs?x=1");
    expect(safeNext("//evil.example")).toBe("/");
    expect(safeNext("/\\evil.example")).toBe("/");
    expect(safeNext("https://evil.example")).toBe("/");
    expect(safeNext("/login?next=/")).toBe("/");
    expect(safeNext(null)).toBe("/");
  });

  it("loginUrl は next をエンコードする", () => {
    expect(loginUrl("/")).toBe("/login?next=%2F");
    expect(loginUrl("/edit?image=1")).toBe("/login?next=%2Fedit%3Fimage%3D1");
  });
});
