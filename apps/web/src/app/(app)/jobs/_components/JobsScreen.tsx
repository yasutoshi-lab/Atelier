"use client";

// ジョブ（/jobs）。見た目の正本は mocks/pc/04_jobs.html・mobile/03_jobs.html、機能は ui-requirements 5.2 節。
// - 上: サーバーの待ち行列（lib/events.ts の queue）
// - 下: 自分のジョブ（GET /api/jobs をカーソルで読み、SSE の job で上書きする）。状態で絞り込み、
//   取り消し・やり直し・結果へのリンク

import { useEffect, useMemo, useState } from "react";
import useSWRInfinite from "swr/infinite";
import { Button, EmptyState, Notice, Segmented, ButtonLink } from "@/components/ui";
import { api } from "@/lib/api";
import { describeError } from "@/lib/errors";
import { jobEvents, jobFromEvent, useJobEvents } from "@/lib/events";
import { isActiveJob } from "@/lib/jobs";
import type { Job, JobAccepted, JobList } from "@/lib/types";
import { JobRows } from "./JobRows";
import styles from "./jobs.module.css";
import { QueueView } from "./QueueView";

const PAGE = 30;

export type JobFilter = "all" | "active" | "done" | "failed";

const FILTERS: ReadonlyArray<{ value: JobFilter; label: string }> = [
  { value: "all", label: "すべて" },
  { value: "active", label: "進行中" },
  { value: "done", label: "完了" },
  { value: "failed", label: "失敗" },
];

export function matchesFilter(job: Job, filter: JobFilter): boolean {
  if (filter === "active") return isActiveJob(job);
  if (filter === "done") return job.status === "done";
  if (filter === "failed") return job.status === "failed" || job.status === "cancelled";
  return true;
}

function getKey(index: number, prev: JobList | null): string | null {
  if (index === 0) return `/api/jobs?limit=${PAGE}`;
  if (!prev?.next_cursor) return null;
  return `/api/jobs?limit=${PAGE}&cursor=${encodeURIComponent(prev.next_cursor)}`;
}

/** 一覧の値に SSE の新しい値を重ね、一覧にまだ無い新しいジョブを前に足す。新しい順。 */
export function mergeJobs(listed: readonly Job[], live: Readonly<Record<string, Job>>): Job[] {
  const byId = new Map<string, Job>();
  for (const j of listed) byId.set(j.id, live[j.id] ? { ...j, ...live[j.id] } : j);
  const oldest = listed.length ? Math.min(...listed.map((j) => Date.parse(j.created_at))) : -Infinity;
  for (const j of Object.values(live)) {
    if (!byId.has(j.id) && Date.parse(j.created_at) >= oldest) byId.set(j.id, j);
  }
  return [...byId.values()].sort((a, b) => Date.parse(b.created_at) - Date.parse(a.created_at));
}

export function JobsScreen() {
  const [filter, setFilter] = useState<JobFilter>("all");
  const [notice, setNotice] = useState<string | null>(null);
  const [busyId, setBusyId] = useState<string | null>(null);
  const events = useJobEvents();
  const { data, error, size, setSize, isLoading, isValidating, mutate } = useSWRInfinite<JobList>(getKey, {
    revalidateFirstPage: true,
  });

  const listed = useMemo(() => (data ?? []).flatMap((p) => p.items ?? []), [data]);
  const jobs = useMemo(() => mergeJobs(listed, events.jobs), [listed, events.jobs]);
  const visible = jobs.filter((j) => matchesFilter(j, filter));
  const hasMore = !!data?.[data.length - 1]?.next_cursor;

  // 状態が変わったら一覧を取り直す（結果の画像・所要時間は一覧の値で埋める）
  const statusSignature = Object.values(events.jobs)
    .map((j) => `${j.id}:${j.status}`)
    .sort()
    .join(",");
  useEffect(() => {
    if (statusSignature) void mutate();
  }, [statusSignature, mutate]);

  // 待ちの位置は行列の値から
  const positions = useMemo(() => {
    const m = new Map<string, number>();
    for (const i of events.queue?.items ?? []) if (i.job_id && i.status === "queued") m.set(i.job_id, i.position);
    return m;
  }, [events.queue]);

  async function act(job: Job, action: "cancel" | "retry") {
    setBusyId(job.id);
    setNotice(null);
    try {
      const res = await api<JobAccepted | Job | { job: Job } | undefined>(
        `/api/jobs/${encodeURIComponent(job.id)}/${action}`,
        { method: "POST" },
      );
      const updated = jobFromEvent(res);
      if (updated) jobEvents().upsertJob(updated);
      else if (action === "cancel") jobEvents().upsertJob({ ...job, cancel_requested: true });
      void mutate();
      void jobEvents().refresh().catch(() => {});
    } catch (e) {
      setNotice(describeError(e));
    } finally {
      setBusyId(null);
    }
  }

  return (
    <div className={styles.screen}>
      <QueueView queue={events.queue} jobs={events.jobs} />

      <section aria-labelledby="my-jobs-heading" className={styles.mine}>
        <div className={styles.mineHead}>
          <h2 id="my-jobs-heading" className={`cap ${styles.heading}`}>
            自分のジョブ
          </h2>
          <Segmented
            label="状態で絞り込む"
            options={FILTERS}
            value={filter}
            onChange={setFilter}
            fit
            className={styles.filter}
          />
        </div>
        {notice ? <Notice tone="err">{notice}</Notice> : null}
        {error && !data ? (
          <Notice tone="err" action={<Button size="sm" onClick={() => mutate()}>読み直す</Button>}>
            {describeError(error)}
          </Notice>
        ) : isLoading ? (
          <div className={styles.skeleton} aria-busy="true" aria-label="読み込み中">
            {Array.from({ length: 4 }, (_, i) => (
              <div key={i} className={`shimmer ${styles.skeletonRow}`} />
            ))}
          </div>
        ) : visible.length === 0 ? (
          <EmptyState
            title={filter === "all" ? "まだジョブはありません" : "この状態のジョブはありません"}
            description={filter === "all" ? "生成画面から送ると、ここに進み具合と結果が出ます。" : undefined}
            action={filter === "all" ? <ButtonLink href="/" size="sm">生成画面へ</ButtonLink> : undefined}
          />
        ) : (
          <JobRows jobs={visible} positions={positions} busyId={busyId} onAct={act} />
        )}
        {hasMore ? (
          <div className={styles.more}>
            <Button size="sm" disabled={isValidating} onClick={() => setSize(size + 1)}>
              もっと見る
            </Button>
          </div>
        ) : null}
      </section>
    </div>
  );
}
