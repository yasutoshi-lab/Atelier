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
  // Phase 3（ジョブ）
  queue_full: "待ち行列にあなたのジョブが 5 件あります。どれかが終わってから送ってください。",
  too_large: "画像が大きすぎます。1 枚 20 MB までにしてください。",
  // Phase 4（編集・説明・ライブラリ）
  invalid_image: "画像を読めませんでした。PNG・JPEG・WEBP・HEIC の画像を選んでください。",
  too_many_images: "画像は 4 枚までです。",
  empty_mark: "印で指定するときは、編集したい場所を赤い印で囲んでください。",
  mark_mismatch: "印の大きさが元画像と合いません。元画像を選び直して、印を描き直してください。",
  unknown: "予期しない理由で失敗しました。時間をおいてやり直し、続くときは管理者に連絡してください。",
  // Phase 2（認証。apps/api/app/router/auth.py・me.py・admin.py の kind）
  not_registered: "この GitHub アカウントは、このサーバーの利用者として登録されていません。管理者に連絡してください。",
  disabled: "このアカウントは無効になっています。管理者に連絡してください。",
  cancelled: "GitHub でのログインを取りやめました。",
  state_invalid: "ログインをやり直してください。",
  github_unreachable: "GitHub につながりません。ネットワークを確認するか、管理者に連絡してください。",
  github_not_configured: "このサーバーでは GitHub でのログインが設定されていません。メールアドレスでログインするか、管理者に連絡してください。",
  invalid_credentials: "メールアドレスかパスワードが違います。",
  reauth_required: "この操作の前に、もう一度本人確認をしてください。",
  signup_expired: "登録の手続きの期限が切れました。もう一度 GitHub でログインしてください。",
  already_registered: "この GitHub アカウントは登録済みです。ログインからどうぞ。",
  email_in_use: "このメールアドレスは、ほかの利用者が使っています。別のものを選んでください。",
  token_invalid: "このリンクは使えません。期限が切れたか、すでに使われています。もう一度手続きしてください。",
  invite_invalid: "この招待リンクは使えません。招待した人に、新しいリンクを頼んでください。",
  access_revoked: "このアカウントはログインできなくなりました。管理者に連絡してください。",
  no_password: "パスワードが設定されていません。GitHub で本人確認をしてください。",
  email_required: "パスワードを使うには、メールアドレスの登録が要ります。管理者に連絡してください。",
  password_required: "GitHub の連携を外すには、先にパスワードを設定してください。",
  already_linked: "GitHub はもう連携しています。",
  not_linked: "GitHub を連携していません。",
  github_mismatch: "連携している GitHub アカウントと違うアカウントでした。連携しているアカウントで確かめてください。",
  github_in_use: "この GitHub アカウントは、ほかの利用者が連携しています。",
  cannot_change_self: "自分の役割と状態は変えられません。ほかの管理者に頼んでください。",
  already_exists: "すでに登録されています。",
  conflict: "すでに登録されています。",
  too_many_requests: "続けて失敗したため、しばらく止めています。時間をおいてやり直してください。",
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

/**
 * ジョブの失敗の理由の短い形（ジョブの一覧の「状態」の下に出す。mocks/pc/04）。
 * 直し方まで書いた文は errorMessage(kind) を使う。
 */
export const JOB_ERROR_SHORT: Record<string, string> = {
  vram: "VRAM 不足",
  timeout: "時間切れ",
  server_stopped: "サーバーが停止しました",
  server_restart: "サーバーの再起動で中断",
  invalid: "入力の誤り",
  unknown: "原因不明",
};

export function jobErrorShort(kind: string | null | undefined): string {
  return (kind && Object.hasOwn(JOB_ERROR_SHORT, kind) ? JOB_ERROR_SHORT[kind] : JOB_ERROR_SHORT.unknown);
}
