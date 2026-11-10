// /invite/[code]（招待）。見た目の正本は doc/design/mocks/pc/12_invite.html（期限切れは source/Invite.dc.html）。
// GET /api/auth/invite/{code} で招待の中身を読み、「GitHub で続ける」で
// /api/auth/github/start?invite=<code> へ送る（ログインできたら初回登録へ）。

import type { Metadata } from "next";
import { InviteView } from "./_components/InviteView";

export const metadata: Metadata = { title: "招待" };

export default async function Page({ params }: PageProps<"/invite/[code]">) {
  const { code } = await params;
  return <InviteView code={code} />;
}
