// /signup（初回登録）。見た目の正本は doc/design/mocks/pc/07_signup.html。
// GitHub で初めてログインした直後に Backend が送ってくる。GitHub の情報は GET /api/auth/signup
// （署名付きの一時 Cookie。10 分）から読み、POST /api/auth/signup で登録する（設計 5.4）。

import type { Metadata } from "next";
import { safeNext } from "@/lib/routes";
import { SignupForm } from "./_components/SignupForm";

export const metadata: Metadata = { title: "初回登録" };

export default async function Page({ searchParams }: PageProps<"/signup">) {
  const { next } = await searchParams;
  return <SignupForm next={safeNext(Array.isArray(next) ? next[0] : next)} />;
}
