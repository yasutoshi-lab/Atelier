"use client";

// ジョブの進み具合と待ち行列の受け口（app-architecture.md 4.1 節・5.3 節）。
//
// - ふだんは SSE（GET /api/jobs/events）を EventSource で受ける。イベントは
//   `queue`（待ち行列。QueueState）と `job`（自分のジョブ。Job か {job: Job}）
// - SSE が切れたら 5 秒ごとのポーリング（GET /api/jobs/queue と GET /api/jobs）に落とし、
//   30 秒ごとに SSE をつなぎ直してみる。最初のイベントが届いたらポーリングをやめる
// - つながっても何も届かない SSE（中継が gzip でためこむなど）も切れたとみなす。Backend は接続の直後に
//   queue を 1 度送るので、SSE_SILENCE_MS のあいだ何も来なければ閉じてポーリングに落とす
// - 画面は useJobEvents() で { mode, queue, jobs } を読む。jobs は id → Job（新しい値で上書きして合わせる）
// - 送信の直後など、応答で受けたジョブは upsertJob() で入れておく（SSE を待たずに画面に出す）
//
// 接続は使う画面があるあいだだけ（retain の数で数える）。ヘッダーの待ち行列が常に使うので、
// (app) の画面にいるあいだは 1 本つながっている。

import { useEffect, useSyncExternalStore } from "react";
import { api } from "./api";
import type { Job, JobList, QueueState } from "./types";

export const EVENTS_URL = "/api/jobs/events";
export const QUEUE_URL = "/api/jobs/queue";
export const JOBS_URL = "/api/jobs";
export const POLL_INTERVAL_MS = 5000;
export const SSE_RETRY_MS = 30000;
/** つながってから最初のイベントまでに待つ時間 */
export const SSE_SILENCE_MS = 8000;
/** ポーリングで取る自分のジョブの件数 */
export const POLL_JOBS_LIMIT = 20;

export type EventsMode = "idle" | "connecting" | "sse" | "polling";

export type JobEventsSnapshot = {
  mode: EventsMode;
  queue: QueueState | null;
  jobs: Readonly<Record<string, Job>>;
  /** 書いている途中の説明文（ジョブの id → 途中の全文）。SSE の `partial` だけが入れる（ポーリングでは出ない） */
  partials: Readonly<Record<string, string>>;
};

/** EventSource のうち使う部分（テストで差し替える） */
export type EventSourceLike = {
  readyState: number;
  onopen: ((ev: Event) => unknown) | null;
  onerror: ((ev: Event) => unknown) | null;
  addEventListener(type: string, listener: (ev: MessageEvent) => void): void;
  close(): void;
};

export type JobEventsDeps = {
  createEventSource: (url: string) => EventSourceLike;
  fetchJson: <T>(path: string) => Promise<T>;
  setTimeout: (fn: () => void, ms: number) => unknown;
  clearTimeout: (id: unknown) => void;
  setInterval: (fn: () => void, ms: number) => unknown;
  clearInterval: (id: unknown) => void;
};

function defaultDeps(): JobEventsDeps {
  return {
    createEventSource: (url) => new EventSource(url, { withCredentials: true }) as unknown as EventSourceLike,
    fetchJson: <T>(path: string) => api<T>(path),
    setTimeout: (fn, ms) => window.setTimeout(fn, ms),
    clearTimeout: (id) => window.clearTimeout(id as number),
    setInterval: (fn, ms) => window.setInterval(fn, ms),
    clearInterval: (id) => window.clearInterval(id as number),
  };
}

function parseData(ev: MessageEvent): unknown {
  try {
    return typeof ev.data === "string" ? JSON.parse(ev.data) : ev.data;
  } catch {
    return null;
  }
}

function isJob(v: unknown): v is Job {
  return typeof v === "object" && v !== null && typeof (v as Job).id === "string" && "status" in v;
}

/** `job` のイベントの本文は Job そのものか {job: Job} */
export function jobFromEvent(data: unknown): Job | null {
  if (isJob(data)) return data;
  if (typeof data === "object" && data !== null && isJob((data as { job?: unknown }).job)) {
    return (data as { job: Job }).job;
  }
  return null;
}

/** `queue` のイベントの本文は QueueState か {queue: QueueState} */
/** `partial` イベントの data（`{job_id, text}`） */
export function partialFromEvent(data: unknown): { jobId: string; text: string } | null {
  if (!data || typeof data !== "object") return null;
  const d = data as { job_id?: unknown; text?: unknown };
  return typeof d.job_id === "string" && typeof d.text === "string" ? { jobId: d.job_id, text: d.text } : null;
}

export function queueFromEvent(data: unknown): QueueState | null {
  if (typeof data !== "object" || data === null) return null;
  if (Array.isArray((data as QueueState).items)) return data as QueueState;
  const inner = (data as { queue?: unknown }).queue;
  if (typeof inner === "object" && inner !== null && Array.isArray((inner as QueueState).items)) {
    return inner as QueueState;
  }
  return null;
}

export class JobEventsClient {
  private deps: JobEventsDeps;
  private listeners = new Set<() => void>();
  private snapshot: JobEventsSnapshot = { mode: "idle", queue: null, jobs: {}, partials: {} };
  private refs = 0;
  private es: EventSourceLike | null = null;
  private pollTimer: unknown = null;
  private retryTimer: unknown = null;
  private stopTimer: unknown = null;
  private silenceTimer: unknown = null;

  constructor(deps: Partial<JobEventsDeps> = {}) {
    this.deps = { ...defaultDeps(), ...deps };
  }

  // ── 読む側 ──

  subscribe = (listener: () => void): (() => void) => {
    this.listeners.add(listener);
    return () => this.listeners.delete(listener);
  };

  getSnapshot = (): JobEventsSnapshot => this.snapshot;

  private set(patch: Partial<JobEventsSnapshot>) {
    this.snapshot = { ...this.snapshot, ...patch };
    for (const l of this.listeners) l();
  }

  /** ジョブを入れる（既にあれば項目ごとに上書き）。 */
  upsertJob(job: Job): void {
    const old = this.snapshot.jobs[job.id];
    this.set({ jobs: { ...this.snapshot.jobs, [job.id]: old ? { ...old, ...job } : job } });
  }

  private upsertJobs(jobs: Job[]): void {
    if (jobs.length === 0) return;
    const next = { ...this.snapshot.jobs };
    for (const job of jobs) {
      const old = next[job.id];
      next[job.id] = old ? { ...old, ...job } : job;
    }
    this.set({ jobs: next });
  }

  // ── 接続 ──

  /** 使い始める。戻り値を呼ぶと使い終わり（0 になったら少し待って切る）。 */
  retain(): () => void {
    this.refs += 1;
    if (this.stopTimer != null) {
      this.deps.clearTimeout(this.stopTimer);
      this.stopTimer = null;
    }
    if (this.snapshot.mode === "idle") {
      // SSE の最初のイベントを待たずに、いまの行列と自分のジョブを 1 度読んでおく
      void this.refresh().catch(() => {});
      this.connect();
    }
    let released = false;
    return () => {
      if (released) return;
      released = true;
      this.refs -= 1;
      if (this.refs === 0) {
        // 画面の移動で一瞬 0 になるのを、つなぎ直さずに済ませる
        this.stopTimer = this.deps.setTimeout(() => {
          this.stopTimer = null;
          if (this.refs === 0) this.stop();
        }, 1000);
      }
    };
  }

  /** すぐに取り直す（ポーリングと同じ口）。送信・取り消しの直後に使う。 */
  async refresh(): Promise<void> {
    const [queue, list] = await Promise.allSettled([
      this.deps.fetchJson<QueueState>(QUEUE_URL),
      this.deps.fetchJson<JobList>(`${JOBS_URL}?limit=${POLL_JOBS_LIMIT}`),
    ]);
    if (queue.status === "fulfilled") {
      const q = queueFromEvent(queue.value);
      if (q) this.set({ queue: q });
    }
    if (list.status === "fulfilled" && Array.isArray(list.value?.items)) {
      this.upsertJobs(list.value.items);
    }
  }

  private connect(): void {
    this.clearRetry();
    this.closeSource();
    if (this.snapshot.mode !== "polling") this.set({ mode: "connecting" });
    let es: EventSourceLike;
    try {
      es = this.deps.createEventSource(EVENTS_URL);
    } catch {
      this.fallBackToPolling();
      return;
    }
    this.es = es;
    const broken = () => {
      if (this.es !== es) return;
      // EventSource は自分でつなぎ直そうとするが、中継で切れ続けることがあるので閉じてポーリングへ
      this.closeSource();
      this.fallBackToPolling();
    };
    // 届いた最初のイベントで SSE が生きていると決める（open だけでは中継がためこんでいる場合がある）
    const alive = () => {
      if (this.es !== es || this.snapshot.mode === "sse") return;
      this.clearSilence();
      this.stopPolling();
      this.clearRetry();
      this.set({ mode: "sse" });
    };
    es.onopen = () => {
      if (this.es !== es) return;
      this.clearSilence();
      this.silenceTimer = this.deps.setTimeout(() => {
        this.silenceTimer = null;
        broken();
      }, SSE_SILENCE_MS);
    };
    es.onerror = broken;
    es.addEventListener("queue", (ev) => {
      if (this.es !== es) return;
      alive();
      const q = queueFromEvent(parseData(ev));
      if (q) this.set({ queue: q });
    });
    es.addEventListener("job", (ev) => {
      if (this.es !== es) return;
      alive();
      const job = jobFromEvent(parseData(ev));
      if (job) this.upsertJob(job);
    });
    es.addEventListener("partial", (ev) => {
      if (this.es !== es) return;
      alive();
      const p = partialFromEvent(parseData(ev));
      if (p) this.set({ partials: { ...this.snapshot.partials, [p.jobId]: p.text } });
    });
  }

  private clearSilence(): void {
    if (this.silenceTimer != null) {
      this.deps.clearTimeout(this.silenceTimer);
      this.silenceTimer = null;
    }
  }

  private fallBackToPolling(): void {
    if (this.refs === 0) {
      this.stop();
      return;
    }
    if (this.pollTimer == null) {
      this.set({ mode: "polling" });
      void this.refresh().catch(() => {});
      this.pollTimer = this.deps.setInterval(() => {
        void this.refresh().catch(() => {});
      }, POLL_INTERVAL_MS);
    }
    this.clearRetry();
    this.retryTimer = this.deps.setTimeout(() => {
      this.retryTimer = null;
      if (this.refs > 0) this.connect();
    }, SSE_RETRY_MS);
  }

  private stopPolling(): void {
    if (this.pollTimer != null) {
      this.deps.clearInterval(this.pollTimer);
      this.pollTimer = null;
    }
  }

  private clearRetry(): void {
    if (this.retryTimer != null) {
      this.deps.clearTimeout(this.retryTimer);
      this.retryTimer = null;
    }
  }

  private closeSource(): void {
    this.clearSilence();
    if (this.es) {
      this.es.onopen = null;
      this.es.onerror = null;
      this.es.close();
      this.es = null;
    }
  }

  /** 接続とタイマーを止める（ジョブの控えは残す）。 */
  stop(): void {
    this.closeSource();
    this.stopPolling();
    this.clearRetry();
    if (this.snapshot.mode !== "idle") this.set({ mode: "idle" });
  }
}

let shared: JobEventsClient | null = null;

/** 画面全体で 1 つの受け口。 */
export function jobEvents(): JobEventsClient {
  shared ??= new JobEventsClient();
  return shared;
}

const SERVER_SNAPSHOT: JobEventsSnapshot = { mode: "idle", queue: null, jobs: {}, partials: {} };

/** 待ち行列と自分のジョブ（SSE か、切れていればポーリング）。 */
export function useJobEvents(): JobEventsSnapshot {
  const client = typeof window === "undefined" ? null : jobEvents();
  useEffect(() => client?.retain(), [client]);
  return useSyncExternalStore(
    client?.subscribe ?? noopSubscribe,
    client?.getSnapshot ?? getServerSnapshot,
    getServerSnapshot,
  );
}

function noopSubscribe() {
  return () => {};
}

function getServerSnapshot() {
  return SERVER_SNAPSHOT;
}

const FINAL_STATUSES = new Set(["done", "failed", "cancelled"]);

/**
 * ジョブが終わる（done・failed・cancelled）まで待つ。SSE の job を見つつ、念のため
 * `intervalMs` ごとに GET /api/jobs/{id} も読む（翻訳のように短いジョブの結果を待つのに使う）。
 */
export function waitForJob(
  id: string,
  { client = jobEvents(), intervalMs = 1500, signal }: { client?: JobEventsClient; intervalMs?: number; signal?: AbortSignal } = {},
): Promise<Job> {
  return new Promise<Job>((resolve, reject) => {
    const release = client.retain();
    let timer: ReturnType<typeof setInterval> | null = null;
    let unsubscribe: () => void = () => {};
    const finish = (fn: () => void) => {
      unsubscribe();
      if (timer) clearInterval(timer);
      signal?.removeEventListener("abort", onAbort);
      release();
      fn();
    };
    const check = (job: Job | undefined) => {
      if (job && FINAL_STATUSES.has(job.status)) finish(() => resolve(job));
    };
    const onAbort = () => finish(() => reject(new DOMException("aborted", "AbortError")));
    if (signal?.aborted) return onAbort();
    signal?.addEventListener("abort", onAbort);
    unsubscribe = client.subscribe(() => check(client.getSnapshot().jobs[id]));
    timer = setInterval(() => {
      api<Job | { job: Job }>(`${JOBS_URL}/${encodeURIComponent(id)}`)
        .then((v) => {
          const job = jobFromEvent(v);
          if (job) {
            client.upsertJob(job);
            check(job);
          }
        })
        .catch(() => {});
    }, intervalMs);
    check(client.getSnapshot().jobs[id]);
  });
}
