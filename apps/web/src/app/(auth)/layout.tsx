// ログイン不要の画面の枠（mocks/pc/06_login・07_signup。モバイルも同じ 1 段組み）。
// 中央に 1 列、下に非商用の 1 行。列の幅は各ページが決める（ログイン 360px、初回登録 440px など）。

import styles from "./auth.module.css";

export default function AuthLayout({ children }: LayoutProps<"/">) {
  return (
    <div className={styles.page}>
      <main className={styles.main}>{children}</main>
      <p className={styles.footer}>モデルと生成物は Qwen Research License に従い、非商用に限ります。</p>
    </div>
  );
}
