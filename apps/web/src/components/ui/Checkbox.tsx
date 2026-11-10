import type { ComponentProps } from "react";
import { cx } from "./cx";
import styles from "./Form.module.css";

export type CheckboxProps = Omit<ComponentProps<"input">, "type"> & {
  /** ラベルの文（リンクを含めてよい） */
  children: React.ReactNode;
  labelClassName?: string;
};

/** ラベル付きのチェックボックス（同意・設定の項目）。 */
export function Checkbox({ children, className, labelClassName, ...rest }: CheckboxProps) {
  return (
    <label className={cx(styles.check, labelClassName)}>
      <input type="checkbox" className={className} {...rest} />
      <span>{children}</span>
    </label>
  );
}

export type RadioProps = Omit<ComponentProps<"input">, "type"> & { children: React.ReactNode };

/** 枠付きの選択肢（初回登録のメールアドレスの選択）。同じ name で並べ、fieldset で包む。 */
export function Radio({ children, className, ...rest }: RadioProps) {
  return (
    <label className={cx(styles.radio, className)}>
      <input type="radio" {...rest} />
      <span>{children}</span>
    </label>
  );
}
