import { cx } from "./cx";
import styles from "./Badge.module.css";

/** accent: 実行中・ok: 完了／受付中・warn: 待ち／読み込み中・err: 失敗／停止中・muted: 取り消し */
export type BadgeTone = "accent" | "ok" | "warn" | "err" | "muted";

/** 状態の点だけ（文字は隣に必ず書く）。 */
export function StatusDot({ tone, className }: { tone: BadgeTone; className?: string }) {
  return <span className={cx(styles.dot, styles[tone], className)} aria-hidden="true" />;
}

/** 状態の点＋文字（「実行中」「待ち · 2 番目」「完了」など）。 */
export function Badge({
  tone,
  children,
  className,
}: {
  tone: BadgeTone;
  children: React.ReactNode;
  className?: string;
}) {
  return (
    <span className={cx(styles.badge, className)}>
      <StatusDot tone={tone} />
      {children}
    </span>
  );
}
