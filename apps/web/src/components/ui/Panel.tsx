import type { ComponentProps, ElementType } from "react";
import { cx } from "./cx";
import styles from "./Panel.module.css";

export type PanelProps = ComponentProps<"section"> & {
  /** 中の要素（既定は section） */
  as?: ElementType;
  /** 面（--s1）を付ける */
  surface?: boolean;
  /** 余白なしで、子の間に区切り線を入れる（行の一覧） */
  flush?: boolean;
};

/** 線で区切ったまとまり。影は使わない。 */
export function Panel({ as: Tag = "section", surface, flush, className, ...rest }: PanelProps) {
  return (
    <Tag
      className={cx(styles.panel, surface && styles.surface, flush && styles.flush, className)}
      {...rest}
    />
  );
}

/** パネルの見出し。 */
export function PanelTitle({ className, ...rest }: ComponentProps<"h2">) {
  return <h2 className={cx(styles.title, className)} {...rest} />;
}
