import Link from "next/link";
import type { ComponentProps } from "react";
import { cx } from "./cx";
import styles from "./Button.module.css";

export type ButtonVariant = "primary" | "secondary" | "ghost" | "danger";
export type ButtonSize = "sm" | "md" | "lg";

type StyleProps = {
  /** primary は白地の主ボタン（1 画面に 1 つ）。既定は secondary（枠だけ） */
  variant?: ButtonVariant;
  /** sm 28px（パネル内の文字ボタン）・md 32px（設定・アカウント）・lg 44px（主ボタン・ログイン）。既定は md */
  size?: ButtonSize;
  /** 幅いっぱい */
  block?: boolean;
};

function classes({ variant = "secondary", size = "md", block }: StyleProps, extra?: string) {
  return cx(styles.button, styles[variant], styles[size], block && styles.block, extra);
}

export type ButtonProps = ComponentProps<"button"> & StyleProps;

/** ボタン。`type` の既定は "button"（フォームの送信は type="submit" を明示する）。 */
export function Button({ variant, size, block, className, type = "button", ...rest }: ButtonProps) {
  return <button type={type} className={classes({ variant, size, block }, className)} {...rest} />;
}

export type ButtonLinkProps = ComponentProps<typeof Link> & StyleProps;

/** ボタンの見た目のリンク（画面の移動に使う）。 */
export function ButtonLink({ variant, size, block, className, ...rest }: ButtonLinkProps) {
  return <Link className={classes({ variant, size, block }, className)} {...rest} />;
}

/** ボタンの中の補助の文字（例: 主ボタンの「Ctrl ↵」）。 */
export function ButtonHint({ children }: { children: React.ReactNode }) {
  return <span className={styles.hint}>{children}</span>;
}
