// /library（ライブラリ）。担当: Phase 4。見た目の正本は doc/design/mocks/pc/05_library.html・mobile/04。
// 中身は _components/LibraryScreen.tsx（Client Component）。画面名の <h1> はヘッダーが出す。

import type { Metadata } from "next";
import { Suspense } from "react";
import { LibraryScreen } from "./_components/LibraryScreen";

export const metadata: Metadata = { title: "ライブラリ" };

export default function Page() {
  // LibraryScreen は useSearchParams（絞り込みと ?image=）を使うので Suspense で包む
  return (
    <Suspense>
      <LibraryScreen />
    </Suspense>
  );
}
