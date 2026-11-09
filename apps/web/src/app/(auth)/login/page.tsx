// /login（ログイン）。担当: Phase 2。見た目の正本は doc/design/mocks/pc/06_login.html。
// このページだけで使う部品は、この下の _components/ に置く（_ で始まるフォルダはルートにならない）。
// 共通の部品は @/components/ui、Backend は @/lib/api（ブラウザ）・@/lib/server-api（サーバー）。

import type { Metadata } from "next";
import styles from "@/app/(auth)/auth.module.css";

export const metadata: Metadata = { title: "ログイン" };

export default function Page() {
  return (
    <div className={styles.placeholder}>
      <h1>Atelier にログイン</h1>
      <p>準備中</p>
    </div>
  );
}
