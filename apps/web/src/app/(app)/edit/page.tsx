// /edit（編集）。担当: Phase 4。見た目の正本は doc/design/mocks/pc/02_edit.html・14_edit_result.html・mobile/05。
// 中身は _components/EditScreen.tsx（Client Component）。画面名の <h1> はヘッダーが出す。

import type { Metadata } from "next";
import { Suspense } from "react";
import { EditScreen } from "./_components/EditScreen";

export const metadata: Metadata = { title: "編集" };

export default function Page() {
  // EditScreen は useSearchParams（?image=・?job=）を使うので Suspense で包む
  return (
    <Suspense>
      <EditScreen />
    </Suspense>
  );
}
