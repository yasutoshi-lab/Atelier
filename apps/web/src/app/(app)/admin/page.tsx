// /admin（管理）。見た目の正本は doc/design/mocks/pc/09_admin.html。
// Phase 2 は「利用者」と「ログインできる人（許可一覧・招待・Organization）」。待ち行列・使用量・サーバーは後の Phase。
// 画面名の <h1> はヘッダーが出す。ここには書かない。

import type { Metadata } from "next";
import { AdminView } from "./_components/AdminView";

export const metadata: Metadata = { title: "管理" };

export default function Page() {
  return <AdminView />;
}
