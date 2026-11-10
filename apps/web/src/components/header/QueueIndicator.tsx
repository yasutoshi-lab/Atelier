"use client";

// ヘッダーの「待ち行列」（ui-requirements 3.3 節、mocks/README 6 節）。
// ■ 担当: Phase 3。いまは固定表示の仮実装。
//   小さな横棒（実行中は --accent、待ちは --s3）＋ 1 行の文（「実行中はあなた · 次に 1 件」
//   「待ち · 2 番目」など）。GET /api/jobs/queue か SSE（/api/jobs/events）の queue で更新する。
//   compact はモバイルのヘッダー（文だけ）。

import styles from "./Header.module.css";

export function QueueIndicator({ compact = false }: { compact?: boolean }) {
  if (compact) return <span className={styles.queueText}>待ち行列 —</span>;
  return (
    <div className={styles.queue}>
      <span className={styles.queueLabel}>待ち行列</span>
      <span className={styles.queueBars} aria-hidden="true">
        <span className={styles.queueBar} />
        <span className={styles.queueBar} />
      </span>
      <span className={styles.queueText}>—</span>
    </div>
  );
}
