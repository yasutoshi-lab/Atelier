// ログインの振り分け（Next.js 16 の Proxy。旧 middleware。app-architecture.md 4.2 節）。
// セッション Cookie の「有無」だけを見る。本物の判定は Backend が行い、Cookie があっても
// 期限切れなら API が 401 を返して、src/lib/api.ts がログインへ送る。
//
// - (app) の画面に Cookie なしで来たら `/login?next=<元のパス>` へ 307
// - (auth) の画面・/api・Next.js の静的ファイルは素通し（matcher で外す）

import { NextResponse, type NextRequest } from "next/server";
import { isPublicPath, loginUrl, SESSION_COOKIE } from "@/lib/routes";

export function proxy(request: NextRequest) {
  const { pathname, search } = request.nextUrl;
  if (isPublicPath(pathname)) return NextResponse.next();
  if (request.cookies.has(SESSION_COOKIE)) return NextResponse.next();
  return NextResponse.redirect(new URL(loginUrl(pathname + search), request.url));
}

export const config = {
  matcher: [
    // /api（Backend への中継）・_next・ファイル名に拡張子のあるもの（favicon.ico など）を除く
    "/((?!api/|_next/|.*\\.[\\w]+$).*)",
  ],
};
