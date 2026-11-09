// /（生成）。担当: Phase 3。見た目の正本は doc/design/mocks/pc/01_generate.html・mobile/01・02。
// 中身は _components/GenerateScreen.tsx（Client Component）。画面名の <h1> はヘッダーが出す。

import type { Metadata } from "next";
import { Suspense } from "react";
import { GenerateScreen } from "./_components/GenerateScreen";

export const metadata: Metadata = { title: "生成" };

export default function Page() {
  // GenerateScreen は useSearchParams（?job=・?from=）を使うので Suspense で包む
  return (
    <Suspense>
      <GenerateScreen />
    </Suspense>
  );
}
