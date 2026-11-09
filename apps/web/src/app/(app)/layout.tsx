// ログインが要る画面の枠。PC は左のアイコン列、モバイルは下のタブバー（mocks/pc/01・mobile/01）。
// 未ログインの振り分けは src/proxy.ts（Cookie の有無）と src/lib/api.ts（401）が行う。
// 画面名（<h1>）はヘッダーが出すので、各ページは <h1> を書かない（src/components/shell/nav.ts の titleFor）。

import { AppShell } from "@/components/shell/AppShell";

export default function AppLayout({ children }: LayoutProps<"/">) {
  return <AppShell>{children}</AppShell>;
}
