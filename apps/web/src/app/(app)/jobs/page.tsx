// /jobs（ジョブ）。担当: Phase 3。見た目の正本は doc/design/mocks/pc/04_jobs.html・mobile/03。
// 中身は _components/JobsScreen.tsx（Client Component）。画面名の <h1> はヘッダーが出す。

import type { Metadata } from "next";
import { JobsScreen } from "./_components/JobsScreen";

export const metadata: Metadata = { title: "ジョブ" };

export default function Page() {
  return <JobsScreen />;
}
