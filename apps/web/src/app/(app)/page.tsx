"use client";

// /（生成）。担当: Phase 3。見た目の正本は doc/design/mocks/pc/01_generate.html・mobile/01・02。
// 中身は _components/GenerateScreen.tsx（Client Component）。画面名の <h1> はヘッダーが出す。
// 動画のモデル（MiniMax-H3。#160）で動いているときは、動画の画面（_components/VideoScreen.tsx）を出す。

import { Suspense } from "react";
import { isVideoModel, useModel } from "@/lib/model";
import { GenerateScreen } from "./_components/GenerateScreen";
import { VideoScreen } from "./_components/VideoScreen";

export default function Page() {
  const { caps } = useModel();
  // どちらも useSearchParams（?job=・?from=）を使うので Suspense で包む
  return <Suspense>{isVideoModel(caps) ? <VideoScreen /> : <GenerateScreen />}</Suspense>;
}
