import { describe, expect, it } from "vitest";
import { formatDate, formatRecent, minutesLeft } from "./datetime";
import { describeDevice } from "./device";

describe("datetime", () => {
  const now = new Date(2026, 10, 9, 14, 30);
  it("いま・今日・それ以前", () => {
    expect(formatRecent(new Date(2026, 10, 9, 14, 29, 30).toISOString(), now)).toBe("いま");
    expect(formatRecent(new Date(2026, 10, 9, 9, 12).toISOString(), now)).toBe("今日 09:12");
    expect(formatRecent(new Date(2026, 10, 4, 18, 40).toISOString(), now)).toBe("11/04 18:40");
    expect(formatRecent(null, now)).toBe("—");
  });
  it("期限の日付と残り分", () => {
    expect(formatDate(new Date(2026, 10, 16).toISOString(), now)).toBe("11/16");
    expect(formatDate(new Date(2027, 0, 5).toISOString(), now)).toBe("2027/01/05");
    expect(minutesLeft(new Date(2026, 10, 9, 14, 34, 1).toISOString(), now)).toBe(5);
    expect(minutesLeft(new Date(2026, 10, 9, 14, 0).toISOString(), now)).toBe(0);
  });
});

describe("describeDevice", () => {
  it("Backend の device を優先し、無ければ User-Agent から作る", () => {
    expect(describeDevice("Safari · iOS", "x")).toBe("Safari · iOS");
    expect(
      describeDevice(null, "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/140.0 Safari/537.36"),
    ).toBe("Chrome · macOS");
    expect(describeDevice(null, "Mozilla/5.0 (Windows NT 10.0; Win64; x64; rv:140.0) Gecko/20100101 Firefox/140.0")).toBe(
      "Firefox · Windows",
    );
    expect(
      describeDevice(null, "Mozilla/5.0 (iPhone; CPU iPhone OS 18_0 like Mac OS X) AppleWebKit/605.1.15 (KHTML, like Gecko) Version/18.0 Mobile/15E148 Safari/604.1"),
    ).toBe("Safari · iOS");
    expect(describeDevice(null, null)).toBe("不明な端末");
  });
});
