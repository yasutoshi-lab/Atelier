// /password/reset/[token]（パスワードの再設定）。担当: Phase 2。見た目の正本は doc/design/mocks/pc/11_password_reset.html。
// このページだけで使う部品は、この下の _components/ に置く（_ で始まるフォルダはルートにならない）。
// 共通の部品は @/components/ui、Backend は @/lib/api（ブラウザ）・@/lib/server-api（サーバー）。

import type { Metadata } from "next";
import styles from "@/app/(auth)/auth.module.css";

export const metadata: Metadata = { title: "パスワードの再設定" };

// Next.js 16: params は Promise。使うときは await する:
//   export default async function Page({ params }: PageProps<"/password/reset/[token]">) {
//     const { token } = await params;
// （PageProps は next typegen が作る型。import は要らない）
export default function Page() {
  return (
    <div className={styles.placeholder}>
      <h1>パスワードの再設定</h1>
      <p>準備中</p>
    </div>
  );
}
