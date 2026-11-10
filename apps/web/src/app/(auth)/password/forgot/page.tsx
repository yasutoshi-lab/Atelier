// /password/forgot（パスワードを忘れた）。見た目の正本は doc/design/mocks/pc/10_password_forgot.html
// （送信済み・メールなしは source/Main.dc.html の mode: sent・noMail）。
// 応答は登録の有無で変えない。メールを送れない構成（MAIL_PROVIDER=none）なら「管理者に連絡」を出す。

import type { Metadata } from "next";
import { ForgotForm } from "./_components/ForgotForm";

export const metadata: Metadata = { title: "パスワードを忘れた" };

export default function Page() {
  return <ForgotForm />;
}
