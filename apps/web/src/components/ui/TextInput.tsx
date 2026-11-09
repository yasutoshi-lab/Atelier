import type { ComponentProps } from "react";
import { cx } from "./cx";
import styles from "./Form.module.css";

export type TextInputProps = Omit<ComponentProps<"input">, "size"> & {
  /** md 34px（パネル内）・lg 42px（ログイン系の画面）。既定は md */
  size?: "md" | "lg";
  /** 入力のエラーがあるとき（aria-invalid と赤い枠） */
  invalid?: boolean;
  /** 数値・シードなど等幅で出す */
  mono?: boolean;
};

export function TextInput({ size = "md", invalid, mono, className, type = "text", ...rest }: TextInputProps) {
  return (
    <input
      type={type}
      aria-invalid={invalid || undefined}
      className={cx(styles.input, size === "lg" && styles.inputLg, mono && "mono", className)}
      {...rest}
    />
  );
}
