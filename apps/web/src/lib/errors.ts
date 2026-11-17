// error.kind → 画面に出す日本語の文言（ui-requirements.md 6.2 節、app-architecture.md 5.3・7 節）。
// 「何が起きたか」と「どうすれば直るか」を 1〜2 文で書く。「エラーが発生しました」のような文は使わない。
//
// 文言はここ 1 か所に置く。画面で kind を見て独自の文を書かない（場面で文を変えたいときは
// ERROR_IN_CONTEXT に「場面.kind」で足す）。
// Backend の kind を足したら、errors.test.ts の BACKEND_KINDS にも足す（テストが apps/api を
// 走査して、文言の無い kind・一覧に無い kind を見つける）。

import { ApiError } from "./api";

export const ERROR_MESSAGES = {
  // ── 共通（apps/api/app/core/errors.py の決まった kind と、HTTPException のステータスの kind）──
  unauthenticated: "ログインの期限が切れました。もう一度ログインしてください。",
  forbidden: "この操作をする権限がありません。必要なら管理者に連絡してください。",
  not_found: "見つかりませんでした。削除されたか、URL が違う可能性があります。",
  invalid: "入力の内容を確かめてください。",
  bad_request: "要求の形が正しくありません。画面を読み込み直して、やり直してください。",
  method_not_allowed: "この操作には対応していません。画面を読み込み直して、やり直してください。",
  conflict: "すでに登録されています。",
  too_large: "送ったデータが大きすぎます。画像は 1 枚 20 MB までにしてください。",
  too_many_requests: "続けて失敗したため、しばらく止めています。時間をおいてやり直してください。",
  internal: "サーバーで予期しない問題が起きました。時間をおいてやり直し、続くときは管理者に連絡してください。",
  db_unavailable: "データベースにつながりません。時間をおいてやり直し、続くときは管理者に連絡してください。",
  secret_unavailable: "サーバーの設定（SESSION_SECRET）が足りません。管理者に連絡してください。",
  origin_not_allowed: "このアドレスからは操作できません。管理者が案内した URL で開き直すか、管理者に ALLOWED_ORIGINS への追加を依頼してください。",
  // 画面だけの kind（fetch そのものが失敗した。src/lib/api.ts）
  network: "サーバーにつながりませんでした。ネットワークを確かめて、やり直してください。",

  // ── ジョブの失敗の理由（JobErrorKind。app-architecture 5.3 節）──
  vram: "VRAM が足りませんでした。参考画像を減らすか、サイズを小さくしてください。",
  timeout: "時間内に終わりませんでした。枚数やステップ数を減らして、やり直してください。",
  server_stopped: "生成サーバーが停止しています。管理者に連絡してください。",
  server_restart: "サーバーの再起動で中断されました。やり直してください。",
  unknown: "予期しない理由で失敗しました。時間をおいてやり直し、続くときは管理者に連絡してください。",

  // ── ジョブの受付・操作（apps/api/app/router/jobs.py・images.py・service/edit.py）──
  queue_full: "待ち行列にあなたのジョブが 5 件あります。どれかが終わってから送ってください。",
  not_cancellable: "このジョブはもう終わっているので、取り消せません。",
  not_editable: "直せるのは、書き終わった説明文だけです。",
  job_active: "待ち・実行中のリクエストは消せません。先に取り消してください。",
  not_retryable: "やり直せるのは、失敗したか取り消したジョブだけです。",
  unsupported_by_model: "いま動いているモデル（MiniMax-H3-Image）では、説明文と翻訳は使えません。",
  model_changed: "このジョブを受け付けた後に、サーバーのモデルが替わりました。同じ条件ではやり直せないので、作り直してください。",
  invalid_image: "画像を読めませんでした。PNG・JPEG・WEBP・HEIC の画像を選んでください。",
  too_many_images: "画像は 4 枚までです。",
  empty_mark: "印で指定するときは、編集したい場所を赤い印で囲んでください。",
  mark_mismatch: "印の大きさが元画像と合いません。元画像を選び直して、印を描き直してください。",

  // ── 認証（apps/api/app/router/auth.py・me.py・admin.py。/login?result= の kind も含む）──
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
  invite_invalid: "この招待リンクは使えません。期限が切れたか、使える回数の上限に達しています。招待した人に、新しいリンクを頼んでください。",
  access_revoked: "このアカウントはログインできなくなりました。管理者に連絡してください。",
  no_password: "パスワードが設定されていません。GitHub で本人確認をしてください。",
  email_required: "パスワードを使うには、メールアドレスの登録が要ります。先にメールアドレスを登録してください。",
  password_required: "GitHub の連携を外すには、先にパスワードを設定してください。",
  already_linked: "GitHub はもう連携しています。",
  not_linked: "GitHub を連携していません。",
  github_mismatch: "連携している GitHub アカウントと違うアカウントでした。連携しているアカウントで確かめてください。",
  github_in_use: "この GitHub アカウントは、ほかの利用者が連携しています。",
  cannot_change_self: "自分の役割と状態は変えられません。ほかの管理者に頼んでください。",
  already_exists: "すでに登録されています。",
} as const satisfies Record<string, string>;

export type KnownErrorKind = keyof typeof ERROR_MESSAGES;

/**
 * 場面ごとに文を変えたい kind（キーは「場面.kind」）。ここに無ければ ERROR_MESSAGES の文。
 * - login: ログイン画面（/login?result= と、メールアドレスでのログイン）
 * - current_password: アカウント画面のパスワード変更の「今のパスワード」の欄
 * - reauth: 本人確認のやり直しのダイアログ（パスワード）
 * - new_password: 新しいパスワードの欄（再設定・変更。Backend の invalid は長さの決まり）
 * - display_name: 表示名の欄
 * - signup: 初回登録（401 は一時 Cookie の期限切れ）
 */
export const ERROR_IN_CONTEXT = {
  "login.not_registered": "このアカウントは、このサーバーの利用者として登録されていません。管理者に連絡してください。",
  "login.github_unreachable": `${ERROR_MESSAGES.github_unreachable}下のメールアドレスでもログインできます。`,
  "current_password.invalid_credentials": "今のパスワードが違います。",
  "current_password.unauthenticated": "今のパスワードが違います。",
  "reauth.invalid_credentials": "パスワードが違います。",
  "reauth.unauthenticated": "パスワードが違います。",
  "reauth.forbidden": "パスワードが違います。",
  "new_password.invalid": "12 文字以上にしてください。",
  "display_name.invalid": "表示名を確かめてください。",
  "signup.unauthenticated": ERROR_MESSAGES.signup_expired,
} as const satisfies Record<string, string>;

type ContextOf<K> = K extends `${infer C}.${string}` ? C : never;
export type ErrorContext = ContextOf<keyof typeof ERROR_IN_CONTEXT>;

export function isKnownErrorKind(kind: string): kind is KnownErrorKind {
  return Object.hasOwn(ERROR_MESSAGES, kind);
}

/** kind の文言。場面を渡せば場面の文を先に探す。知らない kind は unknown の文言。 */
export function errorMessage(kind: string, context?: ErrorContext): string {
  if (context) {
    const key = `${context}.${kind}`;
    if (Object.hasOwn(ERROR_IN_CONTEXT, key)) return ERROR_IN_CONTEXT[key as keyof typeof ERROR_IN_CONTEXT];
  }
  return isKnownErrorKind(kind) ? ERROR_MESSAGES[kind] : ERROR_MESSAGES.unknown;
}

/**
 * 例外から画面に出す文言を作る。ApiError の kind の文言で、知らない kind と ApiError 以外は
 * unknown の文言。Backend の message は開発者向けなので出さない。
 */
export function describeError(err: unknown, context?: ErrorContext): string {
  return err instanceof ApiError ? errorMessage(err.kind, context) : ERROR_MESSAGES.unknown;
}

/** 例外が ApiError で、kind が kinds のどれかか（画面の分岐に使う。文言は errorMessage で）。 */
export function isErrorKind(err: unknown, ...kinds: string[]): err is ApiError {
  return err instanceof ApiError && kinds.includes(err.kind);
}

/**
 * ジョブの失敗の理由の短い形（ジョブの一覧の「状態」の下に出す。mocks/pc/04）。
 * 直し方まで書いた文は errorMessage(kind) を使う。
 */
export const JOB_ERROR_SHORT = {
  vram: "VRAM 不足",
  timeout: "時間切れ",
  server_stopped: "サーバーが停止しました",
  server_restart: "サーバーの再起動で中断",
  invalid: "入力の誤り",
  unknown: "原因不明",
} as const satisfies Record<string, string>;

export function jobErrorShort(kind: string | null | undefined): string {
  return kind && Object.hasOwn(JOB_ERROR_SHORT, kind)
    ? JOB_ERROR_SHORT[kind as keyof typeof JOB_ERROR_SHORT]
    : JOB_ERROR_SHORT.unknown;
}

/** 失敗のあと、条件を直さないとやり直しても同じになる理由か（VRAM 不足・入力の誤り）。 */
export function needsNewConditions(kind: string | null | undefined): boolean {
  return kind === "vram" || kind === "invalid";
}
