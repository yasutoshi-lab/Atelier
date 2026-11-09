"use client";

// 自分のジョブの行。PC は表（ジョブ・状態・開始・所要時間・操作。mocks/pc/04）、
// モバイルは 1 列の一覧（mocks/mobile/03）。同じ値から両方を描き、CSS で出し分ける。

import { useState } from "react";
import { Badge, Button, ButtonLink, cx } from "@/components/ui";
import { useNow } from "@/lib/clock";
import { errorMessage, jobErrorShort, needsNewConditions } from "@/lib/errors";
import {
  elapsedSeconds,
  formatClock,
  formatSeconds,
  formatStart,
  isActiveJob,
  jobSubtitle,
  jobTitle,
  STATUS_LABEL,
  STATUS_TONE,
  thumbUrl,
} from "@/lib/jobs";
import type { Job } from "@/lib/types";
import styles from "./jobs.module.css";

export type JobRowsProps = {
  jobs: Job[];
  /** 待ちの位置（GET /api/jobs/queue の値。job.queue_position より優先） */
  positions: ReadonlyMap<string, number>;
  busyId: string | null;
  onAct: (job: Job, action: "cancel" | "retry") => void;
};

function statusText(job: Job, position: number | undefined): string {
  if (job.status === "queued") {
    const pos = position ?? job.queue?.position;
    return pos ? `待ち · ${pos} 番目` : "待ち · 次";
  }
  if (job.status === "running") {
    if (job.cancel_requested) return "取り消し中";
    if (job.kind === "generate" && job.progress.total > 1) {
      return `実行中 · ${job.progress.done} / ${job.progress.total} 枚`;
    }
    return "実行中";
  }
  return STATUS_LABEL[job.status];
}

function duration(job: Job, now: number): { text: string; muted: boolean } {
  if (job.status === "running") {
    return { text: formatClock(now ? elapsedSeconds(job.started_at, now) : null), muted: false };
  }
  if (job.status === "queued") {
    // 終わるまでの目安
    return { text: job.queue ? `約 ${formatClock(job.queue.eta_seconds)}` : "—", muted: true };
  }
  if (job.seconds != null && job.status === "done") return { text: formatSeconds(job.seconds), muted: false };
  if (job.seconds != null && job.status === "failed") return { text: formatSeconds(job.seconds), muted: false };
  return { text: "—", muted: true };
}

/** 結果を見る先。生成・編集は生成画面（?job=）、説明は説明の画面 */
function resultHref(job: Job): string {
  if (job.kind === "describe") return `/describe?job=${encodeURIComponent(job.id)}`;
  return `/?job=${encodeURIComponent(job.id)}`;
}

function Thumb({ job }: { job: Job }) {
  const first = job.images?.[0]?.id ?? (job.status !== "done" ? job.ref_image_ids?.[0] : undefined);
  return (
    <div className={cx("img-placeholder", styles.thumb)} aria-hidden="true">
      {first ? (
        // eslint-disable-next-line @next/next/no-img-element -- 縮小版は Backend が作る
        <img
          src={thumbUrl(first)}
          alt=""
          loading="lazy"
          className={styles.thumbImg}
          onError={(e) => {
            // 実体が消えた画像（DATA_DIR を移したなど）は枠だけにする
            e.currentTarget.style.visibility = "hidden";
          }}
        />
      ) : null}
    </div>
  );
}

function Actions({
  job,
  busy,
  onAct,
  expanded,
  onToggle,
  compact,
}: {
  job: Job;
  busy: boolean;
  onAct: JobRowsProps["onAct"];
  expanded: boolean;
  onToggle: () => void;
  compact?: boolean;
}) {
  const size = compact ? "md" : "sm";
  if (isActiveJob(job)) {
    const requested = job.cancel_requested;
    return (
      <Button
        size={size}
        disabled={busy || requested}
        onClick={() => onAct(job, "cancel")}
        title={job.status === "running" ? "実行中の 1 枚は終わるまで止まりません。次の 1 枚から止めます。" : undefined}
      >
        {requested ? "取り消し中" : "取り消し"}
      </Button>
    );
  }
  if (job.status === "done") {
    if (job.kind === "translate") {
      return (
        <Button size={size} variant="ghost" aria-expanded={expanded} onClick={onToggle}>
          {expanded ? "訳文を閉じる" : "訳文を見る"}
        </Button>
      );
    }
    return (
      <ButtonLink size={size} href={resultHref(job)}>
        {compact ? "見る" : "結果を見る"}
      </ButtonLink>
    );
  }
  if (job.status === "failed" && job.kind === "generate" && needsNewConditions(job.error?.kind)) {
    return (
      <ButtonLink size={size} href={`/?from=${encodeURIComponent(job.id)}`}>
        {compact ? "やり直す" : "条件を直してやり直す"}
      </ButtonLink>
    );
  }
  if (job.status === "failed") {
    return (
      <Button size={size} disabled={busy} onClick={() => onAct(job, "retry")}>
        やり直す
      </Button>
    );
  }
  // cancelled
  return (
    <Button size={size} variant="ghost" disabled={busy} onClick={() => onAct(job, "retry")}>
      もう一度
    </Button>
  );
}

export function JobRows({ jobs, positions, busyId, onAct }: JobRowsProps) {
  const now = useNow(jobs.some((j) => j.status === "running"));
  const [expanded, setExpanded] = useState<string | null>(null);
  const toggle = (id: string) => setExpanded((v) => (v === id ? null : id));

  return (
    <>
      {/* PC: 表 */}
      <div className={cx(styles.tableWrap, styles.pcOnlyBlock)}>
        <table className={styles.table}>
          <thead>
            <tr>
              <th scope="col">ジョブ</th>
              <th scope="col">状態</th>
              <th scope="col">開始</th>
              <th scope="col">所要時間</th>
              <th scope="col">
                <span className="visually-hidden">操作</span>
              </th>
            </tr>
          </thead>
          <tbody>
            {jobs.map((job) => {
              const d = duration(job, now);
              const sub = jobSubtitle(job);
              return (
                <tr key={job.id} data-testid="job-row" data-job-id={job.id} data-status={job.status}>
                  <td>
                    <div className={styles.jobCell}>
                      <Thumb job={job} />
                      <div className={styles.jobText}>
                        <div>{jobTitle(job)}</div>
                        {sub ? <div className={cx("muted", styles.jobSub)}>{sub}</div> : null}
                        {expanded === job.id && job.result?.text ? (
                          <p className={styles.resultText}>{job.result.text}</p>
                        ) : null}
                      </div>
                    </div>
                  </td>
                  <td>
                    <Badge tone={STATUS_TONE[job.status]}>{statusText(job, positions.get(job.id))}</Badge>
                    {job.status === "failed" ? (
                      <div className={styles.errorShort} title={errorMessage(job.error?.kind ?? "unknown")}>
                        {jobErrorShort(job.error?.kind)}
                      </div>
                    ) : null}
                  </td>
                  <td className="mono muted">{formatStart(job.started_at)}</td>
                  <td className={cx("mono", d.muted && "muted")}>{d.text}</td>
                  <td className={styles.actionsCell}>
                    <Actions
                      job={job}
                      busy={busyId === job.id}
                      onAct={onAct}
                      expanded={expanded === job.id}
                      onToggle={() => toggle(job.id)}
                    />
                  </td>
                </tr>
              );
            })}
          </tbody>
        </table>
      </div>

      {/* モバイル: 一覧 */}
      <ul className={cx(styles.list, styles.mobileOnlyBlock)}>
        {jobs.map((job) => {
          const d = duration(job, now);
          const extra =
            job.status === "running" ? ` · ${d.text}` : job.status === "done" && job.seconds != null ? ` · ${formatSeconds(job.seconds)}` : "";
          return (
            <li key={job.id} className={styles.listItem} data-testid="job-item" data-job-id={job.id} data-status={job.status}>
              <Thumb job={job} />
              <div className={styles.listText}>
                <div>{jobTitle(job)}</div>
                <Badge tone={STATUS_TONE[job.status]} className={styles.listBadge}>
                  {statusText(job, positions.get(job.id))}
                  {extra}
                </Badge>
              </div>
              <Actions
                job={job}
                busy={busyId === job.id}
                onAct={onAct}
                expanded={expanded === job.id}
                onToggle={() => toggle(job.id)}
                compact
              />
              {job.status === "failed" ? <p className={styles.listError}>{errorMessage(job.error?.kind ?? "unknown")}</p> : null}
              {expanded === job.id && job.result?.text ? <p className={styles.listResult}>{job.result.text}</p> : null}
            </li>
          );
        })}
      </ul>
    </>
  );
}
