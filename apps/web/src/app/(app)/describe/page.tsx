// /describe（画像の説明）。担当: Phase 4。見た目の正本は doc/design/mocks/pc/03_describe.html・mobile/06。
// 中身は _components/DescribeScreen.tsx（Client Component）。画面名の <h1> はヘッダーが出す。

import type { Metadata } from "next";
import { Suspense } from "react";
import { DescribeScreen } from "./_components/DescribeScreen";

export const metadata: Metadata = { title: "画像の説明" };

export default function Page() {
  // DescribeScreen は useSearchParams（?image=）を使うので Suspense で包む
  return (
    <Suspense>
      <DescribeScreen />
    </Suspense>
  );
}
