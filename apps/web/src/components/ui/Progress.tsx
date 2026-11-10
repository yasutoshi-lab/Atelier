import { cx } from "./cx";
import styles from "./Progress.module.css";

export type ProgressProps = {
  /** 0〜1 */
  value: number;
  /** 読み上げ名（「2 枚中 1 枚目」など） */
  label: string;
  /** 読み上げる値の文（省略時は百分率） */
  valueText?: string;
  className?: string;
};

/**
 * 10 秒を超える処理の進み具合の線。経過・残りの目安・取り消しは呼び出し側で隣に並べ、
 * まとまり全体を role="status" で包む（mocks/pc/01 の「実行中」の行）。
 */
export function Progress({ value, label, valueText, className }: ProgressProps) {
  const v = Math.min(1, Math.max(0, Number.isFinite(value) ? value : 0));
  const pct = Math.round(v * 100);
  return (
    <div
      role="progressbar"
      aria-label={label}
      aria-valuemin={0}
      aria-valuemax={100}
      aria-valuenow={pct}
      aria-valuetext={valueText}
      className={cx(styles.track, className)}
    >
      <div className={styles.bar} style={{ width: `${pct}%` }} />
    </div>
  );
}
