import { cx } from "./cx";
import styles from "./EmptyState.module.css";

export type EmptyStateProps = {
  title: React.ReactNode;
  description?: React.ReactNode;
  /** 次にすること（ButtonLink など） */
  action?: React.ReactNode;
  className?: string;
};

export function EmptyState({ title, description, action, className }: EmptyStateProps) {
  return (
    <div className={cx(styles.empty, className)}>
      <p className={styles.title}>{title}</p>
      {description ? <p className={styles.description}>{description}</p> : null}
      {action}
    </div>
  );
}
