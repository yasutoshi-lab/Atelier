// /password/reset/[token]（パスワードの再設定）。見た目の正本は doc/design/mocks/pc/11_password_reset.html
// （一致しない・使えないリンクは source/PasswordReset.dc.html の result: mismatch・invalid）。

import type { Metadata } from "next";
import { ResetForm } from "./_components/ResetForm";

export const metadata: Metadata = { title: "パスワードの再設定" };

export default async function Page({ params }: PageProps<"/password/reset/[token]">) {
  const { token } = await params;
  return <ResetForm token={token} />;
}
