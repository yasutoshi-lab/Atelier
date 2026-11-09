import type { ComponentProps } from "react";
import { cx } from "./cx";
import styles from "./Form.module.css";

export type SelectProps = Omit<ComponentProps<"select">, "size"> & {
  size?: "md" | "lg";
  invalid?: boolean;
};

/**
 * ネイティブの select（mocks には無い。選択肢が多いときだけ使い、少ないなら Segmented にする）。
 * 見た目は TextInput にそろえている。
 */
export function Select({ size = "md", invalid, className, ...rest }: SelectProps) {
  return (
    <select
      aria-invalid={invalid || undefined}
      className={cx(styles.input, styles.select, size === "lg" && styles.inputLg, className)}
      {...rest}
    />
  );
}
