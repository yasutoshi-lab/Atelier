// error.kind → 画面に出す日本語の文言（ui-requirements.md 6.2 節、app-architecture.md 5.3 節）。
// 「何が起きたか」と「どうすれば直るか」を 1〜2 文で書く。「エラーが発生しました」のような文は使わない。
// kind を足すときはここに 1 行足す（Phase 2: not_registered・reauth_required など、Phase 3: queue_full など）。

import { ApiError } from "./api";

export const ERROR_MESSAGES = {
  unauthenticated: "ログインの期限が切れました。もう一度ログインしてください。",
  forbidden: "この操作をする権限がありません。必要なら管理者に連絡してください。",
  not_found: "見つかりませんでした。削除されたか、URL が違う可能性があります。",
  invalid: "入力の内容を確かめてください。",
  vram: "VRAM が足りませんでした。参考画像を減らすか、サイズを小さくしてください。",
  timeout: "時間内に終わりませんでした。枚数やステップ数を減らして、やり直してください。",
  server_stopped: "生成サーバーが停止しています。管理者に連絡してください。",
  server_restart: "サーバーの再起動で中断されました。やり直してください。",
  unknown: "予期しない理由で失敗しました。時間をおいてやり直し、続くときは管理者に連絡してください。",
} as const satisfies Record<string, string>;

export type KnownErrorKind = keyof typeof ERROR_MESSAGES;

export function isKnownErrorKind(kind: string): kind is KnownErrorKind {
  return Object.hasOwn(ERROR_MESSAGES, kind);
}

/** kind の文言。知らない kind は unknown の文言。 */
export function errorMessage(kind: string): string {
  return isKnownErrorKind(kind) ? ERROR_MESSAGES[kind] : ERROR_MESSAGES.unknown;
}

/**
 * 例外から画面に出す文言を作る。ApiError の kind の文言で、知らない kind（Backend の internal・
 * db_unavailable など）と ApiError 以外は unknown の文言。Backend の message は開発者向けなので出さない。
 */
export function describeError(err: unknown): string {
  return err instanceof ApiError ? errorMessage(err.kind) : ERROR_MESSAGES.unknown;
}
