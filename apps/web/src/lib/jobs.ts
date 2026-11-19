// ジョブの表示に使う小さな関数（生成画面・ジョブ画面・ヘッダーの待ち行列が共有する）。
// 型は lib/types.ts、文言の鍵は lib/errors.ts。

import type { BadgeTone } from "@/components/ui";
import type { Job, JobKind, JobStatus, QueueItem, ServerStatus } from "./types";

export const ACTIVE_STATUSES: ReadonlySet<JobStatus> = new Set(["queued", "running"]);

export function isActiveJob(job: Pick<Job, "status"> | null | undefined): boolean {
  return !!job && ACTIVE_STATUSES.has(job.status);
}

export const KIND_LABEL: Record<JobKind, string> = {
  generate: "生成",
  edit: "編集",
  describe: "画像の説明",
  translate: "翻訳",
  video: "動画",
};

export const STATUS_LABEL: Record<JobStatus, string> = {
  queued: "待ち",
  running: "実行中",
  done: "完了",
  failed: "失敗",
  cancelled: "取り消し",
};

export const STATUS_TONE: Record<JobStatus, BadgeTone> = {
  queued: "warn",
  running: "accent",
  done: "ok",
  failed: "err",
  cancelled: "muted",
};

/** 「生成 · 2 枚」「翻訳 · 日本語 → 英語」のような 1 行の名前 */
export function jobTitle(job: Pick<Job, "kind" | "params" | "progress">): string {
  const base = KIND_LABEL[job.kind] ?? job.kind;
  if (job.kind === "generate") {
    const n = job.params.n ?? job.progress?.total;
    return n ? `${base} · ${n} 枚` : base;
  }
  if (job.kind === "video") {
    const s = Number(job.params.seconds);
    // 音声の作り直し（#165）・延長（#163）は延ばした長さ
    if (job.params.audio_redo) return "動画の音声の作り直し";
    if (job.params.extend) return s ? `動画の延長 · +${s} 秒` : "動画の延長";
    return s ? `${base} · ${s} 秒` : base;
  }
  if (job.kind === "translate") {
    return job.params.target === "ja" ? `${base} · 英語 → 日本語` : `${base} · 日本語 → 英語`;
  }
  return base;
}

/** 一覧の 2 行目に出す文（プロンプト・指示・訳す文） */
export function jobSubtitle(job: Pick<Job, "params">): string {
  const p = job.params;
  return String(p.prompt_ja || p.prompt || p.instruction || p.text || "");
}

/** 秒 → 「0:08」「1:04」「1:02:03」 */
export function formatClock(seconds: number | null | undefined): string {
  if (seconds == null || !Number.isFinite(seconds) || seconds < 0) return "—";
  const s = Math.round(seconds);
  const h = Math.floor(s / 3600);
  const m = Math.floor((s % 3600) / 60);
  const ss = String(s % 60).padStart(2, "0");
  return h > 0 ? `${h}:${String(m).padStart(2, "0")}:${ss}` : `${m}:${ss}`;
}

/** 所要時間（「18.2s」。1 分以上は「1:04」） */
export function formatSeconds(seconds: number | null | undefined): string {
  if (seconds == null || !Number.isFinite(seconds)) return "—";
  return seconds < 60 ? `${seconds.toFixed(1)}s` : formatClock(seconds);
}

/** 「約 45 秒」「約 2 分」 */
export function formatAbout(seconds: number | null | undefined): string {
  if (seconds == null || !Number.isFinite(seconds)) return "—";
  const s = Math.max(1, Math.round(seconds));
  if (s < 90) return `約 ${s} 秒`;
  return `約 ${Math.round(s / 60)} 分`;
}

const TIME_FMT = new Intl.DateTimeFormat("ja-JP", { hour: "2-digit", minute: "2-digit" });
const DATE_TIME_FMT = new Intl.DateTimeFormat("ja-JP", {
  month: "numeric",
  day: "numeric",
  hour: "2-digit",
  minute: "2-digit",
});

/** 開始の時刻。今日なら「14:21」、ほかの日は「11/8 14:21」 */
export function formatStart(iso: string | null | undefined, now: Date = new Date()): string {
  if (!iso) return "—";
  const d = new Date(iso);
  if (Number.isNaN(d.getTime())) return "—";
  return d.toDateString() === now.toDateString() ? TIME_FMT.format(d) : DATE_TIME_FMT.format(d);
}

/** 経過秒（started_at から now まで） */
export function elapsedSeconds(startedAt: string | null | undefined, now: number = Date.now()): number | null {
  if (!startedAt) return null;
  const t = Date.parse(startedAt);
  return Number.isNaN(t) ? null : Math.max(0, (now - t) / 1000);
}

/** 1 枚あたりの目安（秒）。Backend は送る前の目安を返さないので、設計 5.3 節の既定（生成 20 秒／枚） */
export const DEFAULT_SECONDS_PER_IMAGE = 20;

/** モデルの推奨値（GET /api/server/status の defaults。読めるまでは Turbo 版の 8・1.0） */
export function modelDefaults(status: ServerStatus | null | undefined): { steps: number; cfg_scale: number } {
  return status?.defaults ?? { steps: 8, cfg_scale: 1.0 };
}

/** 行列で position の前にあるジョブの目安の合計（＝開始までの目安。秒） */
export function startInSeconds(items: readonly QueueItem[], position: number): number {
  return items.filter((i) => i.position < position).reduce((s, i) => s + i.eta_seconds, 0);
}

/** ジョブの開始までの目安。job.queue.eta_seconds は終わるまでなので、行列があれば前の分だけを足す */
export function jobStartIn(job: Pick<Job, "id" | "queue">, items: readonly QueueItem[] | null | undefined): number | null {
  if (!job.queue) return null;
  if (items?.length) return startInSeconds(items, job.queue.position);
  return null;
}

/** ヘッダーの 1 行（「実行中はあなた · 次に 1 件」「待ち · 2 番目」「空いています」） */
export function queueSummary(items: readonly QueueItem[]): string {
  if (items.length === 0) return "空いています";
  const running = items.find((i) => i.status === "running");
  const waiting = items.filter((i) => i.status === "queued").length;
  const mine = items.filter((i) => i.mine && i.status === "queued").sort((a, b) => a.position - b.position)[0];
  if (mine) return `待ち · ${mine.position} 番目`;
  if (running?.mine) return waiting ? `実行中はあなた · 次に ${waiting} 件` : "実行中はあなた";
  return waiting ? `実行中 · 待ち ${waiting} 件` : "実行中 1 件";
}

/** 結果の画像の URL（設計 5.5 節） */
export function thumbUrl(imageId: string): string {
  return `/api/images/${encodeURIComponent(imageId)}/thumb`;
}

export function fileUrl(imageId: string): string {
  return `/api/images/${encodeURIComponent(imageId)}/file`;
}

/** "896x1184" → [896, 1184]。読めなければ null */
export function parseSize(size: string | null | undefined): [number, number] | null {
  const m = /^(\d+)\s*[x×]\s*(\d+)$/i.exec(size ?? "");
  if (!m) return null;
  const w = Number(m[1]);
  const h = Number(m[2]);
  return w > 0 && h > 0 ? [w, h] : null;
}
