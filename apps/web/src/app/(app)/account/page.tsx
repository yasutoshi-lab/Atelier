// /account（アカウント）。見た目の正本は doc/design/mocks/pc/08_account.html・mobile/07_account.html。
// 画面名の <h1> はヘッダーが出す。ここには書かない。
//
// 戻ってきたときの知らせ（クエリ）:
//   ?password=required  一時パスワードでログインした（パスワードの変更を求める）
//   ?result=<kind>      GitHub の認可から戻った（Backend の callback が付ける。apps/api/app/router/auth.py）
//                       成功: reauthed・linked・refreshed／失敗: cancelled・state_invalid・github_unreachable・
//                       github_mismatch・github_in_use・already_linked

import type { Metadata } from "next";
import { AccountView, type AccountFlash } from "./_components/AccountView";

export const metadata: Metadata = { title: "アカウント" };

function first(v: string | string[] | undefined): string | undefined {
  return Array.isArray(v) ? v[0] : v;
}

export default async function Page({ searchParams }: PageProps<"/account">) {
  const sp = await searchParams;
  const flash: AccountFlash = {
    passwordRequired: first(sp.password) === "required",
    result: first(sp.result) ?? null,
  };
  return <AccountView flash={flash} />;
}
