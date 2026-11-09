import { cx } from "./cx";
import styles from "./Notice.module.css";

export type NoticeTone = "neutral" | "ok" | "warn" | "err";

export type NoticeProps = {
  /** err は role="alert"（自動で消さない）、ほかは role="status" */
  tone?: NoticeTone;
  /** banner は画面の最上部の帯（--s2 の面と点） */
  variant?: "box" | "banner";
  title?: React.ReactNode;
  /** 右端のボタン（「続ける」など） */
  action?: React.ReactNode;
  className?: string;
  children: React.ReactNode;
};

/**
 * 処理のエラー・注意・完了の通知。何が起きたかと、どうすれば直るかを書く（文言は src/lib/errors.ts）。
 * 1 ページに 1 つまで。入力のエラーは Field の error に出す。
 */
export function Notice({ tone = "neutral", variant = "box", title, action, className, children }: NoticeProps) {
  return (
    <div
      role={tone === "err" ? "alert" : "status"}
      className={cx(styles.notice, variant === "banner" ? styles.banner : styles[tone], className)}
    >
      {variant === "banner" ? <span className={cx(styles.dot, styles[tone])} aria-hidden="true" /> : null}
      <div className={styles.body}>
        {title ? <p className={styles.title}>{title}</p> : null}
        {children}
      </div>
      {action ? <div className={styles.action}>{action}</div> : null}
    </div>
  );
}
