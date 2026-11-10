"use client";

// 編集・説明の画面で、送ったジョブ 1 件を追う（生成画面の GenerateScreen と同じ考え方）。
// SSE（lib/events.ts）の値を優先し、まだ届いていなければ GET /api/jobs/{id} を 1 度読む。

import { useMemo } from "react";
import useSWR from "swr";
import { ApiError } from "@/lib/api";
import { jobFromEvent, useJobEvents } from "@/lib/events";
import { jobStartIn } from "@/lib/jobs";
import type { Job } from "@/lib/types";

export function useTrackedJob(jobId: string | null, onMissing?: () => void) {
  const events = useJobEvents();
  const live = jobId ? events.jobs[jobId] : undefined;
  const { data } = useSWR<Job | { job: Job }>(
    jobId && !live ? `/api/jobs/${encodeURIComponent(jobId)}` : null,
    {
      revalidateOnFocus: false,
      onError: (err) => {
        if (err instanceof ApiError && err.status === 404) onMissing?.();
      },
    },
  );
  const job = useMemo<Job | null>(() => {
    const base = live ?? jobFromEvent(data) ?? null;
    if (!base) return null;
    const item = events.queue?.items.find((i) => i.job_id === base.id);
    return item && base.status === "queued" && base.queue?.position !== item.position
      ? { ...base, queue: { position: item.position, eta_seconds: base.queue?.eta_seconds ?? item.eta_seconds } }
      : base;
  }, [live, data, events.queue]);
  const items = events.queue?.items ?? [];
  return {
    job,
    queue: events.queue,
    /** 待っているジョブの開始までの目安（秒） */
    startIn: job?.status === "queued" ? jobStartIn(job, items) : null,
    /** 送る前の「開始まで」（行列が空になるまで） */
    queueEta: events.queue ? events.queue.eta_seconds : null,
    /** 書いている途中の説明文（SSE の partial。無ければ null） */
    partial: jobId ? (events.partials[jobId] ?? null) : null,
  };
}
