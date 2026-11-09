import { cx } from "./cx";
import styles from "./Form.module.css";

export type FieldProps = {
  /** 欄の id。ラベルの htmlFor と、hint・error の id（`${id}-hint`・`${id}-error`）の元になる */
  id: string;
  label: React.ReactNode;
  /** ラベルの右に出す小さな文字（文字数・「2 / 4」・注意など） */
  aside?: React.ReactNode;
  /** 欄の下の補足 */
  hint?: React.ReactNode;
  /** 入力のエラー。欄のそばに出す（値は消さない。ui-requirements 6.2） */
  error?: React.ReactNode;
  className?: string;
  children: React.ReactNode;
};

/** 欄の aria-describedby に渡す id を作る。 */
export function describedBy(id: string, opts: { hint?: unknown; error?: unknown }) {
  const ids = [opts.hint ? `${id}-hint` : null, opts.error ? `${id}-error` : null].filter(Boolean);
  return ids.length ? ids.join(" ") : undefined;
}

/**
 * ラベル・欄・補足・エラーのまとまり。欄そのものは children に渡す。
 *
 *   <Field id="seed" label="シード" error={err}>
 *     <TextInput id="seed" invalid={!!err} aria-describedby={describedBy("seed", { error: err })} />
 *   </Field>
 */
export function Field({ id, label, aside, hint, error, className, children }: FieldProps) {
  return (
    <div className={cx(styles.field, className)}>
      <div className={styles.labelRow}>
        <label className={styles.label} htmlFor={id}>
          {label}
        </label>
        {aside ? <span className={styles.aside}>{aside}</span> : null}
      </div>
      {children}
      {hint ? (
        <p id={`${id}-hint`} className={styles.hint}>
          {hint}
        </p>
      ) : null}
      {error ? (
        <p id={`${id}-error`} className={styles.error}>
          {error}
        </p>
      ) : null}
    </div>
  );
}
