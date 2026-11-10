import type { ComponentProps } from "react";
import { cx } from "./cx";
import styles from "./Chip.module.css";

export type ChipProps = Omit<ComponentProps<"button">, "type"> & {
  /** 押された状態（絞り込みの選択中は白地） */
  pressed?: boolean;
};

/** 押せるチップ（絞り込み・よく使う指示）。 */
export function Chip({ pressed, className, ...rest }: ChipProps) {
  return (
    <button
      type="button"
      aria-pressed={pressed}
      className={cx(styles.chip, className)}
      {...rest}
    />
  );
}

export type TagChipProps = {
  children: React.ReactNode;
  /** 外すボタンの読み上げ名（例: 「octocat を許可一覧から外す」） */
  removeLabel?: string;
  onRemove?: () => void;
  className?: string;
};

/** 値を表すチップ。onRemove があれば × のボタンを付ける（許可一覧など）。 */
export function TagChip({ children, removeLabel, onRemove, className }: TagChipProps) {
  return (
    <span className={cx(styles.chip, onRemove && styles.removable, className)}>
      {children}
      {onRemove ? (
        <button type="button" className={styles.remove} aria-label={removeLabel ?? "外す"} onClick={onRemove}>
          <svg width="12" height="12" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" aria-hidden="true">
            <path d="M6 6l12 12M18 6L6 18" />
          </svg>
        </button>
      ) : null}
    </span>
  );
}
