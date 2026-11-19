// リクエストの履歴（生成・編集・説明の画面の「履歴」）の一覧の読み方。
// 1 件 = 1 つのジョブ（同時に作った n 枚は 1 件）。GET /api/jobs?kind= を新しい順に読む。

import type { EditJob, Job, JobKind } from "@/lib/types";

export const HISTORY_PAGE = 20;

/** 履歴に出すジョブの種類（翻訳は出さない） */
export type HistoryKind = Extract<JobKind, "generate" | "edit" | "describe" | "video">;

/** GET /api/jobs のキー（SWR）。 */
export function historyUrl(kind: HistoryKind, cursor?: string | null): string {
  const p = new URLSearchParams({ kind, limit: String(HISTORY_PAGE) });
  if (cursor) p.set("cursor", cursor);
  return `/api/jobs?${p.toString()}`;
}

/** 1 行目の文: 生成はプロンプト（元の日本語があればそれ）、編集は指示、説明は説明文（無ければ指示）。 */
export function historyText(job: Pick<Job, "kind" | "params" | "result">): string {
  const p = job.params;
  if (job.kind === "edit") return String(p.instruction_ja || p.instruction || p.prompt || "");
  if (job.kind === "describe") {
    const text = typeof job.result?.text === "string" ? job.result.text : "";
    return text || String(p.prompt || "");
  }
  return String(p.prompt_ja || p.prompt || "");
}

/** 縮小版に使う画像: 結果の 1 枚目 → 編集の元画像 → 参考画像・説明した画像の 1 枚目。 */
export function historyThumbId(job: Pick<EditJob, "images" | "ref_image_ids" | "source_image_id">): string | null {
  return job.images?.[0]?.id ?? job.source_image_id ?? job.ref_image_ids?.[0] ?? null;
}

const DATE_TIME = new Intl.DateTimeFormat("ja-JP", { month: "numeric", day: "numeric", hour: "2-digit", minute: "2-digit" });

/** 2 行目: 「11/10 18:31 · 4 枚」。生成の枚数は、できた枚数（無ければ頼んだ枚数）。 */
export function historyMeta(job: Pick<Job, "kind" | "params" | "images" | "created_at">): string {
  const parts = [DATE_TIME.format(new Date(job.created_at))];
  if (job.kind === "generate") {
    const n = job.images?.length || Number(job.params.n) || 0;
    if (n) parts.push(`${n} 枚`);
  }
  if (job.kind === "describe") {
    const n = (job as Job).ref_image_ids?.length ?? 0;
    if (n > 1) parts.push(`画像 ${n} 枚`);
  }
  return parts.join(" · ");
}
