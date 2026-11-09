// サーバー側（Server Component・Route Handler・Server Function）から Backend を呼ぶ
// （app-architecture.md 4.3 節）。rewrites を通らず API_ORIGIN へ直接つなぎ、
// 受けたリクエストの Cookie をそのまま転送する。
//
// Next.js 16 では cookies() は Promise を返す（await が要る）。cookies() を使うページは動的描画になる。
//
//   const me = await serverApi<Me>("/api/me");              // 失敗は ApiError を投げる
//   const me = await serverApiOrNull<Me>("/api/me");        // 401 なら null（ログインへ送るのは呼び出し側）

import "server-only";
import { cookies } from "next/headers";
import { ApiError, toApiError } from "./api";

export function apiOrigin(): string {
  return process.env.API_ORIGIN ?? "http://127.0.0.1:8000";
}

export type ServerApiOptions = Omit<RequestInit, "body"> & { json?: unknown; body?: BodyInit };

export async function serverApi<T = unknown>(
  path: string,
  options: ServerApiOptions = {},
): Promise<T> {
  const { json, body, headers, ...rest } = options;
  const h = new Headers(headers);
  if (!h.has("Accept")) h.set("Accept", "application/json");
  const cookieHeader = (await cookies()).toString();
  if (cookieHeader) h.set("Cookie", cookieHeader);
  let payload: BodyInit | undefined = body;
  if (json !== undefined) {
    h.set("Content-Type", "application/json");
    payload = JSON.stringify(json);
  }

  let res: Response;
  try {
    res = await fetch(new URL(path, apiOrigin()), {
      cache: "no-store",
      ...rest,
      headers: h,
      body: payload,
    });
  } catch {
    throw new ApiError(0, "unknown", "Backend につながりませんでした");
  }
  if (!res.ok) throw await toApiError(res);
  if (res.status === 204) return undefined as T;
  const type = res.headers.get("Content-Type") ?? "";
  if (!type.includes("application/json")) return undefined as T;
  return (await res.json()) as T;
}

/** 401 のときだけ null を返す（未ログインの判定に使う）。ほかの失敗は投げる。 */
export async function serverApiOrNull<T = unknown>(
  path: string,
  options?: ServerApiOptions,
): Promise<T | null> {
  try {
    return await serverApi<T>(path, options);
  } catch (err) {
    if (err instanceof ApiError && err.status === 401) return null;
    throw err;
  }
}
