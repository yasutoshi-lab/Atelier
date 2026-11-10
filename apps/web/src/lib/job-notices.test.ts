import { afterEach, describe, expect, it } from "vitest";
import { finishedOutside, jobNotices } from "./job-notices";
import type { Job } from "./types";

function job(id: string, kind: Job["kind"], status: Job["status"]): Job {
  return { id, kind, status } as Job;
}

describe("job-notices", () => {
  afterEach(() => jobNotices.reset());

  it("待ち・実行中から完了・失敗に変わった、今の画面の外のジョブだけ", () => {
    const prev = {
      a: job("a", "generate", "running"),
      b: job("b", "edit", "queued"),
      c: job("c", "translate", "running"),
      d: job("d", "describe", "running"),
      e: job("e", "generate", "done"),
    };
    const next = {
      a: job("a", "generate", "done"),
      b: job("b", "edit", "failed"),
      c: job("c", "translate", "done"),
      d: job("d", "describe", "cancelled"),
      e: job("e", "generate", "done"),
      f: job("f", "generate", "done"),
    };
    expect(finishedOutside(prev, next, "/library").map((j) => j.id)).toEqual(["a", "b"]);
    // 生成の画面にいれば、生成の完了は画面の中で見えている
    expect(finishedOutside(prev, next, "/").map((j) => j.id)).toEqual(["b"]);
    // ジョブ画面では知らせない
    expect(finishedOutside(prev, next, "/jobs")).toEqual([]);
  });

  it("バッジはジョブ画面を開くと消え、表示は閉じるまで残る", () => {
    jobNotices.push([job("a", "generate", "done"), job("b", "edit", "failed")]);
    expect(jobNotices.get().unseen).toBe(2);
    jobNotices.seen();
    expect(jobNotices.get().unseen).toBe(0);
    expect(jobNotices.get().notices.map((n) => n.id)).toEqual(["a", "b"]);
    jobNotices.dismiss("b");
    expect(jobNotices.get().notices.map((n) => n.id)).toEqual(["a"]);
  });
});
