import { cx } from "./cx";
import styles from "./Spinner.module.css";

export type SpinnerProps = {
  /** 読み上げる文（「翻訳中」など）。showLabel で画面にも出す */
  label?: string;
  showLabel?: boolean;
  size?: number;
  className?: string;
};

/** 2〜10 秒の待ちに使う。10 秒を超える処理は Progress を使い、途中で切り替えない。 */
export function Spinner({ label = "読み込み中", showLabel, size = 14, className }: SpinnerProps) {
  return (
    <span role="status" className={cx(styles.spinner, className)}>
      <span className={styles.ring} style={{ width: size, height: size }} aria-hidden="true" />
      <span className={showLabel ? undefined : "visually-hidden"}>{label}</span>
    </span>
  );
}
