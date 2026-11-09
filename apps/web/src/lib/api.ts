// ブラウザから Backend を呼ぶ薄い包み（app-architecture.md 4.3 節）。
// - URL は同一オリジンの `/api/...`（next.config.ts の rewrites が Backend へ中継する）
// - Cookie は same-origin で送る。JSON を送り、JSON を受ける
// - エラーの応答 `{"error": {"kind", "message"}}` は ApiError にして投げる
// - 401 はログインへ送る（`/login?next=<今のパス>`）。ただし /api/auth/* は除く（ログインの失敗も 401 のため）
//
// サーバー側（RSC・Route Handler）からは src/lib/server-api.ts を使う。

import { isPublicPath, loginUrl } from "./routes";
import type { ErrorBody, FieldError } from "./types";

export class ApiError extends Error {
  /** HTTP のステータス。通信できなかったときは 0 */
  readonly status: number;
  /** 画面の文言の鍵（src/lib/errors.ts） */
  readonly kind: string;
  /** 422 invalid のときの欄ごとの理由（Field の error に出す） */
  readonly fields: FieldError[];

  /** message は開発者向け（Backend の説明）。画面には errors.ts の文言を出す */
  constructor(status: number, kind: string, message: string, fields: FieldError[] = []) {
    super(message);
    this.name = "ApiError";
    this.status = status;
    this.kind = kind;
    this.fields = fields;
  }
}

export type ApiOptions = Omit<RequestInit, "body"> & {
  /** JSON で送る本文。`body` と同時には使わない */
  json?: unknown;
  /** FormData など JSON 以外の本文（multipart のアップロード） */
  body?: BodyInit;
  /** false にすると 401 でもログインへ送らない（既定は true。/api/auth/* は常に送らない） */
  redirectOn401?: boolean;
};

/** Backend が error の本文を返さなかったときに、ステータスから kind を決める。 */
export function kindFromStatus(status: number): string {
  if (status === 401) return "unauthenticated";
  if (status === 403) return "forbidden";
  if (status === 404) return "not_found";
  if (status === 400 || status === 422) return "invalid";
  if (status === 507) return "vram";
  if (status === 504) return "timeout";
  if (status === 502 || status === 503) return "server_stopped";
  return "unknown";
}

function isErrorBody(value: unknown): value is ErrorBody {
  if (typeof value !== "object" || value === null) return false;
  const error = (value as { error?: unknown }).error;
  return (
    typeof error === "object" &&
    error !== null &&
    typeof (error as { kind?: unknown }).kind === "string"
  );
}

/** 失敗の応答を ApiError にする。本文が決まりの形でなければステータスから決める。 */
export async function toApiError(res: Response): Promise<ApiError> {
  let body: unknown = null;
  try {
    body = await res.json();
  } catch {
    // 本文が JSON でない（中継の 502 の HTML など）
  }
  if (isErrorBody(body)) {
    const { kind, message, fields } = body.error;
    return new ApiError(res.status, kind, message ?? "", Array.isArray(fields) ? fields : []);
  }
  return new ApiError(res.status, kindFromStatus(res.status), res.statusText);
}

/** 画面の移動（テストで差し替えるために包んでいる）。 */
export const browserNavigation = {
  assign(url: string): void {
    window.location.assign(url);
  },
};

/** 今の画面のパスを `next` に付けてログインへ送る。ログイン系の画面にいるときは何もしない。 */
export function redirectToLogin(): void {
  if (typeof window === "undefined") return;
  const { pathname, search } = window.location;
  if (isPublicPath(pathname)) return;
  browserNavigation.assign(loginUrl(pathname + search));
}

/**
 * Backend を呼ぶ。`path` は `/api/` から書く（SWR のキーと同じ文字列にするため）。
 * 204 などの本文が無い応答は undefined を返す。
 */
export async function api<T = unknown>(path: string, options: ApiOptions = {}): Promise<T> {
  const { json, body, redirectOn401 = true, headers, ...rest } = options;
  const h = new Headers(headers);
  if (!h.has("Accept")) h.set("Accept", "application/json");
  let payload: BodyInit | undefined = body;
  if (json !== undefined) {
    h.set("Content-Type", "application/json");
    payload = JSON.stringify(json);
  }

  let res: Response;
  try {
    res = await fetch(path, { ...rest, headers: h, body: payload, credentials: "same-origin" });
  } catch {
    throw new ApiError(0, "network", "サーバーにつながりませんでした");
  }

  if (!res.ok) {
    const err = await toApiError(res);
    if (res.status === 401 && redirectOn401 && !path.startsWith("/api/auth/")) {
      redirectToLogin();
    }
    throw err;
  }

  if (res.status === 204) return undefined as T;
  const type = res.headers.get("Content-Type") ?? "";
  if (!type.includes("application/json")) return undefined as T;
  return (await res.json()) as T;
}

/** SWR の fetcher。キーは `/api/...` の URL。 */
export function fetcher<T = unknown>(path: string): Promise<T> {
  return api<T>(path);
}
