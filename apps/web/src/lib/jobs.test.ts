import { describe, expect, it } from "vitest";
import { formatAbout, formatClock, formatSeconds, jobTitle, queueSummary, startInSeconds } from "./jobs";
import type { QueueItem } from "./types";

const item = (p: Partial<QueueItem>): QueueItem => ({
  position: 0,
  kind: "generate",
  status: "queued",
  eta_seconds: 20,
  mine: false,
  job_id: null,
  ...p,
});

describe("jobs", () => {
  it("時間の書式", () => {
    expect(formatClock(8)).toBe("0:08");
    expect(formatClock(64)).toBe("1:04");
    expect(formatClock(3723)).toBe("1:02:03");
    expect(formatClock(null)).toBe("—");
    expect(formatSeconds(18.24)).toBe("18.2s");
    expect(formatAbout(45)).toBe("約 45 秒");
    expect(formatAbout(600)).toBe("約 10 分");
  });

  it("ヘッダーの待ち行列の文", () => {
    expect(queueSummary([])).toBe("空いています");
    expect(queueSummary([item({ status: "running", mine: true }), item({ position: 1 })])).toBe(
      "実行中はあなた · 次に 1 件",
    );
    expect(
      queueSummary([item({ status: "running" }), item({ position: 1 }), item({ position: 2, mine: true, job_id: "x" })]),
    ).toBe("待ち · 2 番目");
    expect(queueSummary([item({ status: "running" })])).toBe("実行中 1 件");
  });

  it("開始までの目安は前にあるジョブの合計", () => {
    const items = [item({ status: "running", eta_seconds: 10 }), item({ position: 1, eta_seconds: 25 }), item({ position: 2 })];
    expect(startInSeconds(items, 2)).toBe(35);
    expect(startInSeconds(items, 0)).toBe(0);
  });

  it("ジョブの名前", () => {
    expect(jobTitle({ kind: "generate", params: { n: 2 }, progress: { done: 0, total: 2 } })).toBe("生成 · 2 枚");
    expect(jobTitle({ kind: "translate", params: { target: "en" }, progress: { done: 0, total: 1 } })).toBe(
      "翻訳 · 日本語 → 英語",
    );
  });
});
