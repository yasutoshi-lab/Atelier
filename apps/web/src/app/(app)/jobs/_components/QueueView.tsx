"use client";

// サーバーの待ち行列（mocks/pc/04 の上・mobile/03 の上）。ほかの人のジョブは種類と目安だけ。
// 横棒の長さは目安の時間に比例させ、実行中は経過で塗る。自分の待ちのジョブは枠で示す。

import { cx } from "@/components/ui";
import { useNow } from "@/lib/clock";
import { elapsedSeconds, formatAbout, formatClock, KIND_LABEL, startInSeconds } from "@/lib/jobs";
import type { Job, QueueItem, QueueState } from "@/lib/types";
import styles from "./jobs.module.css";

/** 自分のジョブなら n 枚まで出す（ほかの人のジョブは種類だけ） */
function itemTitle(item: QueueItem, job: Job | undefined): string {
  const base = KIND_LABEL[item.kind] ?? item.kind;
  const n = job?.kind === "generate" ? (job.params.n ?? job.progress.total) : null;
  return n ? `${base} ${n} 枚` : base;
}

export function QueueView({ queue, jobs }: { queue: QueueState | null; jobs: Readonly<Record<string, Job>> }) {
  const items = [...(queue?.items ?? [])].sort((a, b) => a.position - b.position);
  const now = useNow(items.some((i) => i.status === "running"));
  const total = queue?.eta_seconds ?? 0;
  const jobOf = (i: QueueItem) => (i.job_id ? jobs[i.job_id] : undefined);
  /** 実行中の経過（自分のジョブだけ分かる） */
  const elapsedOf = (i: QueueItem) => {
    const job = jobOf(i);
    return job && now ? elapsedSeconds(job.started_at, now) : null;
  };

  return (
    <section aria-labelledby="queue-heading" className={styles.queue}>
      <div className={styles.sectionHead}>
        <h2 id="queue-heading" className={cx("cap", styles.heading)}>
          <span className={styles.pcOnly}>サーバーの</span>待ち行列
        </h2>
        <span className={cx("muted", styles.pcOnly, styles.headNote)}>ほかの人のジョブは種類と目安だけを表示します</span>
        {items.length ? (
          <span className={cx("muted mono", styles.headEnd)}>
            <span className={styles.pcOnly}>すべて終わるまで</span>
            <span className={styles.mobileOnly}>全部で</span> 約 {formatClock(total)}
          </span>
        ) : null}
      </div>
      {queue == null ? (
        <p className="muted">待ち行列を読み込んでいます。</p>
      ) : items.length === 0 ? (
        <p className={cx("muted", styles.queueEmpty)}>待ち行列は空です。送ったジョブはすぐに始まります。</p>
      ) : (
        <>
          {/* 横棒（PC は棒の下に名前、モバイルは棒だけで、下に一覧） */}
          <ol className={styles.queueBars}>
            {items.map((item, i) => {
              const eta = item.eta_seconds;
              const elapsed = item.status === "running" ? elapsedOf(item) : null;
              // 実行中は経過 ÷（経過＋残り）で塗る。経過が分からない（ほかの人のジョブ）なら半分
              const fill = item.status === "running" ? (elapsed != null ? elapsed / Math.max(1, elapsed + eta) : 0.5) : 0;
              const job = jobOf(item);
              return (
                <li key={item.job_id ?? `q-${i}`} className={styles.queueItem} style={{ flexGrow: Math.max(8, eta + (elapsed ?? 0)) }}>
                  <div
                    className={cx(styles.queueTrack, item.mine && item.status === "queued" && styles.queueTrackMine)}
                    aria-hidden="true"
                  >
                    {item.status === "running" ? <div className={styles.queueFill} style={{ width: `${fill * 100}%` }} /> : null}
                  </div>
                  <div className={styles.pcOnly}>
                    <div className={cx(styles.queueTitle, !item.mine && styles.queueTitleOther)}>
                      {itemTitle(item, job)} {item.mine ? <span className="muted">· あなた</span> : null}
                    </div>
                    <div className={cx("muted mono", styles.queueSub)}>
                      {item.status === "running"
                        ? elapsed != null
                          ? `実行中 · ${formatClock(elapsed)} / 約 ${formatClock(elapsed + eta)}`
                          : `実行中 · 残り 約 ${formatClock(eta)}`
                        : item.mine
                          ? `待ち ${item.position} · 開始まで ${formatAbout(startInSeconds(items, item.position))}`
                          : `待ち ${item.position} · 約 ${formatClock(eta)}`}
                    </div>
                  </div>
                </li>
              );
            })}
          </ol>
          <ol className={cx(styles.queueList, styles.mobileOnlyBlock)}>
            {items.map((item, i) => (
              <li key={item.job_id ?? `ql-${i}`} className={styles.queueListItem}>
                <span className={cx("muted mono", styles.queuePos)}>{item.status === "running" ? "実行中" : item.position}</span>
                <span className={cx(!item.mine && styles.queueTitleOther)}>
                  {itemTitle(item, jobOf(item))} {item.mine ? <span className="muted">· あなた</span> : null}
                </span>
                <span className={cx("muted mono", styles.queueListEnd)}>
                  {item.status === "running"
                    ? elapsedOf(item) != null
                      ? formatClock(elapsedOf(item))
                      : `残り ~${formatClock(item.eta_seconds)}`
                    : item.mine
                      ? `開始 ~${formatClock(startInSeconds(items, item.position))}`
                      : `~${formatClock(item.eta_seconds)}`}
                </span>
              </li>
            ))}
          </ol>
        </>
      )}
    </section>
  );
}
