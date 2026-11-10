"use client";

import { cx } from "./cx";
import styles from "./Segmented.module.css";

export type SegmentedOption<T extends string | number> = { value: T; label: React.ReactNode };

export type SegmentedProps<T extends string | number> = {
  /** 読み上げ名（見出しの id を渡すなら labelledBy） */
  label?: string;
  labelledBy?: string;
  options: ReadonlyArray<SegmentedOption<T>>;
  value: T;
  onChange: (value: T) => void;
  /** 幅いっぱいに等分（既定）か、中身の幅か */
  fit?: boolean;
  className?: string;
};

/** 少数の選択肢から 1 つ選ぶ（aria-pressed のボタンの並び）。 */
export function Segmented<T extends string | number>({
  label,
  labelledBy,
  options,
  value,
  onChange,
  fit,
  className,
}: SegmentedProps<T>) {
  return (
    <div
      role="group"
      aria-label={label}
      aria-labelledby={labelledBy}
      className={cx(styles.group, fit && styles.fit, className)}
    >
      {options.map((o) => (
        <button
          key={String(o.value)}
          type="button"
          aria-pressed={o.value === value}
          className={styles.option}
          onClick={() => onChange(o.value)}
        >
          {o.label}
        </button>
      ))}
    </div>
  );
}
