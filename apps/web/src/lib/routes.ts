// ログインの振り分けに使う決まりごと。proxy.ts（サーバー側）と api.ts（ブラウザ側）の両方が使う。

/** Backend が発行するセッション Cookie の名前（app-architecture.md 5.4 節）。 */
export const SESSION_COOKIE = "atelier_session";

export const LOGIN_PATH = "/login";

/** ログインしなくても開ける画面（(auth) のルートグループ）。先頭一致で見る。 */
export const PUBLIC_PATH_PREFIXES = ["/login", "/signup", "/invite", "/password"] as const;

export function isPublicPath(pathname: string): boolean {
  return PUBLIC_PATH_PREFIXES.some((p) => pathname === p || pathname.startsWith(`${p}/`));
}

/**
 * `next` に入れてよい戻り先だけを返す。自分のオリジンの絶対パス（`/` で始まり `//` や `/\` で始まらない）
 * 以外は `/` にする（オープンリダイレクトを防ぐ）。ログイン画面そのものへは戻さない。
 */
export function safeNext(raw: string | null | undefined): string {
  if (!raw || !raw.startsWith("/") || raw.startsWith("//") || raw.startsWith("/\\")) return "/";
  if (isPublicPath(raw.split(/[?#]/)[0])) return "/";
  return raw;
}

/** `/login?next=<元のパス>` を作る。 */
export function loginUrl(next: string): string {
  const target = safeNext(next);
  return `${LOGIN_PATH}?next=${encodeURIComponent(target)}`;
}
