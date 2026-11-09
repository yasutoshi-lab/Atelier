// /login（ログイン）。見た目の正本は doc/design/mocks/pc/06_login.html（結果の表示は source/Login.dc.html）。
// GitHub から戻ったときの結果は `?error=<kind>&login=<GitHub のユーザー名>` で受け取る（ui-requirements 4.2）。

import type { Metadata } from "next";
import { safeNext } from "@/lib/routes";
import { parseLoginResult } from "../_lib/auth";
import { LoginForm } from "./_components/LoginForm";

export const metadata: Metadata = { title: "ログイン" };

function first(v: string | string[] | undefined): string | null {
  return (Array.isArray(v) ? v[0] : v) ?? null;
}

export default async function Page({ searchParams }: PageProps<"/login">) {
  const sp = await searchParams;
  const result = parseLoginResult({ error: first(sp.error), result: first(sp.result) });
  return <LoginForm next={safeNext(first(sp.next))} result={result} githubLogin={first(sp.login)} />;
}
