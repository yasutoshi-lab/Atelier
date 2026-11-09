// /settings（設定）。見た目の正本は doc/design/mocks/pc/13_settings.html。
// Phase 2 では表示だけ（保存は Phase 4 で GET/PUT /api/me/settings につなぐ）。
// 画面名の <h1> はヘッダーが出す。ここには書かない。

import type { Metadata } from "next";
import { SettingsView } from "./_components/SettingsView";

export const metadata: Metadata = { title: "設定" };

export default function Page() {
  return <SettingsView />;
}
