"use client";

// ヘッダーの「待ち行列」（ui-requirements 3.3 節、mocks/README 6 節）。
// 小さな横棒（実行中は --accent、待ちは --s3、自分のジョブは枠付き）＋ 1 行の文
// （「実行中はあなた · 次に 1 件」「待ち · 2 番目」など）。値は lib/events.ts（SSE の queue。
// 切れていれば 5 秒ごとのポーリング）。ジョブ画面は本文に行列を出すので、ここは処理の決まりの 1 行にする（mocks/pc/04）。
// compact はモバイルのヘッダー（文だけ。いまは ServerStatus の compact が続けて出す）。

import { usePathname } from "next/navigation";
import { cx } from "@/components/ui";
import { useJobEvents } from "@/lib/events";
import { queueSummary } from "@/lib/jobs";
import styles from "./Header.module.css";

const MAX_BARS = 6;

export function QueueIndicator({ compact = false }: { compact?: boolean }) {
  const pathname = usePathname();
  const { queue } = useJobEvents();
  const items = queue?.items ?? [];
  const text = queue ? queueSummary(items) : "—";

  if (compact) return <span className={styles.queueText}>待ち行列 {text}</span>;
  if (pathname === "/jobs") {
    return <span className={styles.queueLabel}>GPU 1 枚で 1 件ずつ順に処理します</span>;
  }
  const bars = items.slice(0, MAX_BARS);
  return (
    <div className={styles.queue} data-testid="queue-indicator">
      <span className={styles.queueLabel}>待ち行列</span>
      <span className={styles.queueBars} aria-hidden="true">
        {bars.length === 0 ? <span className={styles.queueBar} /> : null}
        {bars.map((item, i) => (
          <span
            key={item.job_id ?? `q-${i}`}
            className={cx(
              styles.queueBar,
              item.status === "running" && styles.queueBarRunning,
              item.mine && item.status !== "running" && styles.queueBarMine,
            )}
          />
        ))}
      </span>
      <span className={styles.queueText}>
        {text}
        {items.length ? <span className="visually-hidden">（全部で {items.length} 件）</span> : null}
      </span>
    </div>
  );
}
