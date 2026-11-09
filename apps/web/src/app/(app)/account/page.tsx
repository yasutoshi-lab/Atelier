// /account（アカウント）。担当: Phase 2。見た目の正本は doc/design/mocks/pc/08_account.html・mobile/07。
// このページだけで使う部品は、この下の _components/ に置く（_ で始まるフォルダはルートにならない）。
// 共通の部品は @/components/ui、Backend は @/lib/api（ブラウザ）・@/lib/server-api（サーバー）。
// 画面名の <h1> はヘッダーが出す。ここには書かない。

import type { Metadata } from "next";
import styles from "@/app/(app)/app.module.css";

export const metadata: Metadata = { title: "アカウント" };

export default function Page() {
  return (
    <section className={styles.placeholder} aria-labelledby="placeholder-title">
      <h2 id="placeholder-title">アカウント</h2>
      <p>準備中</p>
    </section>
  );
}
