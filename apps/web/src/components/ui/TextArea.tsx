import type { ComponentProps } from "react";
import { cx } from "./cx";
import styles from "./Form.module.css";

export type TextAreaProps = ComponentProps<"textarea"> & { invalid?: boolean };

/** 複数行の入力（プロンプト・指示）。PC 14px・モバイル 16px。 */
export function TextArea({ invalid, className, ...rest }: TextAreaProps) {
  return (
    <textarea
      aria-invalid={invalid || undefined}
      className={cx(styles.textarea, className)}
      {...rest}
    />
  );
}
