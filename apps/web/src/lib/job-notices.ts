"use client";

// 画面の外で終わったジョブの知らせ（ui-requirements 5.2 節「通知」、6.2 節）。
// - 完了: ジョブのタブ（アイコン列・タブバー）のバッジと、数秒で消える小さな表示（role="status"）
// - 失敗: 消えない表示（role="alert"）。閉じるまで残す
// ジョブ画面を開くとバッジを消す。翻訳は入力欄の中で待つので知らせない。
// 判定は純粋な関数（finishedOutside）にして、状態は小さな外部ストアに置く（AppShell の JobNotifier が書く）。

import { useSyncExternalStore } from "react";
import { ACTIVE_STATUSES } from "./jobs";
import type { Job } from "./types";

/** そのジョブの結果を出している画面（ここにいれば、画面の中で終わりが見えている） */
const SCREEN_OF: Partial<Record<Job["kind"], string>> = { generate: "/", edit: "/edit", describe: "/describe" };

/**
 * 前の状態から今の状態で「待ち・実行中 → 完了・失敗」に変わったジョブのうち、今の画面の外のもの。
 * 取り消しは自分の操作なので知らせない。
 */
export function finishedOutside(
  prev: Readonly<Record<string, Job>>,
  next: Readonly<Record<string, Job>>,
  pathname: string,
): Job[] {
  if (pathname === "/jobs") return [];
  const out: Job[] = [];
  for (const job of Object.values(next)) {
    const before = prev[job.id];
    if (!before || !ACTIVE_STATUSES.has(before.status)) continue;
    if (job.status !== "done" && job.status !== "failed") continue;
    if (job.kind === "translate") continue;
    if (SCREEN_OF[job.kind] === pathname) continue;
    out.push(job);
  }
  return out;
}

export type JobNotice = { id: string; job: Job };

type State = { unseen: number; notices: JobNotice[] };

let state: State = { unseen: 0, notices: [] };
const listeners = new Set<() => void>();

function set(next: State) {
  state = next;
  for (const l of listeners) l();
}

export const jobNotices = {
  push(jobs: Job[]) {
    if (!jobs.length) return;
    const fresh = jobs.filter((j) => !state.notices.some((n) => n.id === j.id));
    set({ unseen: state.unseen + jobs.length, notices: [...state.notices, ...fresh.map((job) => ({ id: job.id, job }))] });
  },
  dismiss(id: string) {
    set({ ...state, notices: state.notices.filter((n) => n.id !== id) });
  },
  /** ジョブ画面を開いた: バッジを消す（失敗の表示は閉じるまで残す） */
  seen() {
    if (state.unseen) set({ ...state, unseen: 0 });
  },
  reset() {
    set({ unseen: 0, notices: [] });
  },
  subscribe(l: () => void) {
    listeners.add(l);
    return () => listeners.delete(l);
  },
  get(): State {
    return state;
  },
};

const EMPTY: State = { unseen: 0, notices: [] };

export function useJobNotices(): State {
  return useSyncExternalStore(jobNotices.subscribe, jobNotices.get, () => EMPTY);
}
