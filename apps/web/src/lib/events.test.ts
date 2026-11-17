import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import {
  EVENTS_URL,
  JobEventsClient,
  jobFromEvent,
  POLL_INTERVAL_MS,
  QUEUE_URL,
  SSE_RETRY_MS,
  SSE_SILENCE_MS,
  type EventSourceLike,
} from "./events";
import type { Job, JobList, QueueState } from "./types";

class FakeEventSource implements EventSourceLike {
  static instances: FakeEventSource[] = [];
  readyState = 0;
  onopen: ((ev: Event) => unknown) | null = null;
  onerror: ((ev: Event) => unknown) | null = null;
  closed = false;
  listeners = new Map<string, Array<(ev: MessageEvent) => void>>();
  constructor(public url: string) {
    FakeEventSource.instances.push(this);
  }
  addEventListener(type: string, fn: (ev: MessageEvent) => void) {
    this.listeners.set(type, [...(this.listeners.get(type) ?? []), fn]);
  }
  close() {
    this.closed = true;
    this.readyState = 2;
  }
  open() {
    this.readyState = 1;
    this.onopen?.(new Event("open"));
  }
  fail() {
    this.onerror?.(new Event("error"));
  }
  emit(type: string, data: unknown) {
    for (const fn of this.listeners.get(type) ?? []) fn(new MessageEvent(type, { data: JSON.stringify(data) }));
  }
}

function job(id: string, patch: Partial<Job> = {}): Job {
  return {
    id,
    kind: "generate",
    status: "running",
    params: { prompt: "p", n: 2 },
    ref_image_ids: [],
    progress: { done: 0, total: 2 },
    cancel_requested: false,
    error: null,
    result: null,
    images: [],
    queue: { position: 0, eta_seconds: 40 },
    created_at: "2026-11-09T05:00:00Z",
    started_at: "2026-11-09T05:00:01Z",
    finished_at: null,
    seconds: null,
    ...patch,
  };
}

const QUEUE: QueueState = {
  length: 1,
  eta_seconds: 40,
  items: [{ position: 0, kind: "generate", status: "running", eta_seconds: 40, mine: true, job_id: "j1" }],
};

describe("JobEventsClient", () => {
  let fetchJson: ReturnType<typeof vi.fn>;
  let client: JobEventsClient;
  let resumeListeners: Array<() => void>;

  beforeEach(() => {
    vi.useFakeTimers();
    FakeEventSource.instances = [];
    fetchJson = vi.fn(async (path: string) => {
      if (path === QUEUE_URL) return QUEUE;
      return { items: [job("j1", { progress: { done: 1, total: 2 } })], next_cursor: null } satisfies JobList;
    });
    resumeListeners = [];
    client = new JobEventsClient({
      createEventSource: (url) => new FakeEventSource(url),
      fetchJson: fetchJson as never,
      onResume: (fn) => {
        resumeListeners.push(fn);
        return () => {
          resumeListeners = resumeListeners.filter((f) => f !== fn);
        };
      },
    });
  });

  afterEach(() => {
    client.stop();
    vi.useRealTimers();
  });

  it("使い始めると SSE につなぎ、queue と job のイベントを反映する", () => {
    const release = client.retain();
    const es = FakeEventSource.instances[0];
    expect(es.url).toBe(EVENTS_URL);
    expect(client.getSnapshot().mode).toBe("connecting");
    es.open();
    // open だけではまだ決めない（最初のイベントで決める）
    expect(client.getSnapshot().mode).toBe("connecting");

    es.emit("queue", QUEUE);
    expect(client.getSnapshot().mode).toBe("sse");
    es.emit("job", job("j1"));
    es.emit("job", job("j1", { progress: { done: 1, total: 2 } }));
    const snap = client.getSnapshot();
    expect(snap.queue).toEqual(QUEUE);
    expect(snap.jobs.j1.progress).toEqual({ done: 1, total: 2 });
    // つないだときに 1 度だけ読む（行列と自分のジョブ）。あとは SSE だけ
    expect(fetchJson).toHaveBeenCalledTimes(2);
    release();
  });

  it("partial のイベントで、書いている途中の説明文をジョブごとに持つ", () => {
    const release = client.retain();
    const es = FakeEventSource.instances[0];
    es.open();
    es.emit("partial", { job_id: "j1", text: "猫が" });
    es.emit("partial", { job_id: "j1", text: "猫が窓辺で" });
    es.emit("partial", { job_id: "j2", text: "犬" });
    es.emit("partial", { text: "job_id が無いものは捨てる" });
    expect(client.getSnapshot().partials).toEqual({ j1: "猫が窓辺で", j2: "犬" });
    expect(client.getSnapshot().mode).toBe("sse");
    release();
  });

  it("購読者に変化を知らせる", () => {
    const listener = vi.fn();
    client.subscribe(listener);
    client.retain();
    FakeEventSource.instances[0].open();
    FakeEventSource.instances[0].emit("job", job("j1"));
    expect(listener).toHaveBeenCalled();
  });

  it("SSE が切れたら閉じて 5 秒ごとのポーリングに落とし、30 秒後につなぎ直す", async () => {
    client.retain();
    const first = FakeEventSource.instances[0];
    first.open();
    first.emit("queue", QUEUE);
    await vi.advanceTimersByTimeAsync(0);
    fetchJson.mockClear();
    first.fail();

    expect(first.closed).toBe(true);
    expect(client.getSnapshot().mode).toBe("polling");
    // 落ちた直後に 1 回
    expect(fetchJson).toHaveBeenCalledTimes(2);
    await vi.advanceTimersByTimeAsync(POLL_INTERVAL_MS);
    expect(fetchJson).toHaveBeenCalledTimes(4);
    await vi.advanceTimersByTimeAsync(POLL_INTERVAL_MS);
    expect(fetchJson).toHaveBeenCalledTimes(6);
    // ポーリングで受けた値が反映される
    expect(client.getSnapshot().queue).toEqual(QUEUE);
    expect(client.getSnapshot().jobs.j1.progress.done).toBe(1);

    await vi.advanceTimersByTimeAsync(SSE_RETRY_MS - 2 * POLL_INTERVAL_MS);
    expect(FakeEventSource.instances).toHaveLength(2);
    // つなぎ直しが終わるまではポーリングを続ける
    expect(client.getSnapshot().mode).toBe("polling");
    const second = FakeEventSource.instances[1];
    second.open();
    expect(client.getSnapshot().mode).toBe("polling");
    second.emit("queue", QUEUE);
    expect(client.getSnapshot().mode).toBe("sse");
    const calls = fetchJson.mock.calls.length;
    await vi.advanceTimersByTimeAsync(POLL_INTERVAL_MS * 3);
    expect(fetchJson).toHaveBeenCalledTimes(calls);
  });

  it("つながっても何も届かない SSE（中継がためこむ）はポーリングに落とす", async () => {
    client.retain();
    const es = FakeEventSource.instances[0];
    es.open();
    await vi.advanceTimersByTimeAsync(0);
    fetchJson.mockClear();
    await vi.advanceTimersByTimeAsync(SSE_SILENCE_MS);
    expect(es.closed).toBe(true);
    expect(client.getSnapshot().mode).toBe("polling");
    expect(fetchJson).toHaveBeenCalled();
  });

  it("つなぎ直しも失敗したら、ポーリングを続けてまた 30 秒後に試す", async () => {
    client.retain();
    FakeEventSource.instances[0].fail();
    await vi.advanceTimersByTimeAsync(SSE_RETRY_MS);
    expect(FakeEventSource.instances).toHaveLength(2);
    FakeEventSource.instances[1].fail();
    expect(client.getSnapshot().mode).toBe("polling");
    await vi.advanceTimersByTimeAsync(SSE_RETRY_MS);
    expect(FakeEventSource.instances).toHaveLength(3);
  });

  it("使う画面が無くなったら少し待って切る（すぐ使い直せば切らない）", async () => {
    const release = client.retain();
    const es = FakeEventSource.instances[0];
    es.open();
    release();
    const again = client.retain();
    await vi.advanceTimersByTimeAsync(2000);
    expect(es.closed).toBe(false);
    again();
    await vi.advanceTimersByTimeAsync(2000);
    expect(es.closed).toBe(true);
    expect(client.getSnapshot().mode).toBe("idle");
  });

  it("待ち・実行中のジョブが終わったら revision が増える（終わったジョブの上書きでは増えない）", () => {
    client.upsertJob(job("j1"));
    expect(client.getSnapshot().revision).toBe(0);
    client.upsertJob(job("j1", { status: "done" }));
    expect(client.getSnapshot().revision).toBe(1);
    client.upsertJob(job("j1", { status: "done" }));
    client.upsertJob(job("j2", { status: "done" }));
    expect(client.getSnapshot().revision).toBe(1);
  });

  it("画面に戻ったら SSE をつなぎ直し、手元で実行中のジョブを読み直す（#145）", async () => {
    const release = client.retain();
    const first = FakeEventSource.instances[0];
    first.open();
    first.emit("queue", QUEUE);
    first.emit("job", job("j9"));
    await vi.advanceTimersByTimeAsync(0);
    // バックグラウンドの間に j9 が終わった。SSE はつなぎ直しても実行中のジョブしか送らない
    fetchJson.mockImplementation(async (path: string) => {
      if (path === QUEUE_URL) return { length: 0, eta_seconds: 0, items: [] } satisfies QueueState;
      if (path === "/api/jobs/j9") return { job: job("j9", { status: "done", images: [] }) };
      return { items: [], next_cursor: null } satisfies JobList;
    });
    const before = client.getSnapshot().revision;
    expect(resumeListeners).toHaveLength(1);
    resumeListeners[0]();
    await vi.advanceTimersByTimeAsync(0);
    expect(first.closed).toBe(true);
    expect(FakeEventSource.instances).toHaveLength(2);
    expect(fetchJson).toHaveBeenCalledWith("/api/jobs/j9");
    const snap = client.getSnapshot();
    expect(snap.jobs.j9.status).toBe("done");
    expect(snap.revision).toBeGreaterThan(before);
    release();
  });

  it("使っていなければ戻っても何もせず、止めたら見張りを外す", async () => {
    const release = client.retain();
    release();
    vi.advanceTimersByTime(1000);
    expect(resumeListeners).toHaveLength(0);
    const n = fetchJson.mock.calls.length;
    await client.resume();
    expect(fetchJson.mock.calls.length).toBe(n);
    expect(FakeEventSource.instances).toHaveLength(1);
  });

  it("upsertJob は項目ごとに上書きする", () => {
    client.upsertJob(job("j1", { images: [] }));
    client.upsertJob({ ...job("j1"), status: "done" });
    expect(client.getSnapshot().jobs.j1.status).toBe("done");
  });
});

describe("jobFromEvent", () => {
  it("Job か {job: Job} を受ける", () => {
    expect(jobFromEvent(job("a"))?.id).toBe("a");
    expect(jobFromEvent({ job: job("b"), queue: { position: 0, eta_seconds: 1 } })?.id).toBe("b");
    expect(jobFromEvent({ nope: 1 })).toBeNull();
    expect(jobFromEvent(null)).toBeNull();
  });
});
