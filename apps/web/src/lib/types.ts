// Backend の応答の型（app-architecture.md 7 節）。Backend の実装に合わせて各 Phase で足す・直す。
// 正本は apps/api の pydantic のモデル（例: app/router/me.py の MeResponse）。

/** 422 invalid の欄ごとの理由。loc は ["email"] のような欄の位置 */
export type FieldError = {
  loc: Array<string | number>;
  message: string;
};

/**
 * エラーの応答（apps/api/app/core/errors.py）。`kind` は画面の文言の鍵（src/lib/errors.ts）。
 * `message` は開発者向けの説明で、画面にそのまま出さない。
 */
export type ErrorBody = {
  error: {
    kind: string;
    message: string;
    fields?: FieldError[];
  };
};

export type Role = "user" | "admin";

/** GitHub の連携（連携していなければ null） */
export type GitHubLink = { login: string; avatar_url: string | null };

/** 利用者（apps/api/app/router/_schemas.py の UserOut） */
export type UserOut = {
  id: string;
  display_name: string;
  email: string | null;
  role: Role;
  github: GitHubLink | null;
  has_password: boolean;
  /** 管理者が一時パスワードを発行した直後。画面はパスワードの変更へ送る */
  must_change_password: boolean;
  disabled: boolean;
  created_at: string;
  last_login_at: string | null;
};

/** セッション（_schemas.py の SessionInfo） */
export type SessionInfo = {
  id: string;
  /** ISO 8601。期限 5 分前に画面が延長を促す */
  expires_at: string;
  remember: boolean;
  reauth_at: string | null;
};

/** GET /api/me（apps/api/app/router/me.py の MeResponse） */
export type Me = {
  user: UserOut;
  role: Role;
  session: SessionInfo;
  usage?: {
    today: number;
    week: number;
    daily_limit: number | null;
    weekly_limit: number | null;
  };
};

// ── Phase 2（認証・アカウント・管理）。正本は apps/api/app/router/auth.py・me.py・admin.py ──

/** GET /api/auth/signup。初回登録の画面に出す GitHub の情報（署名付きの一時 Cookie から） */
export type SignupInfo = {
  github: { login: string; name: string | null; avatar_url: string | null };
  /** GitHub で確認済みのメールアドレス（主のものが先頭。無ければ空） */
  emails: string[];
  /** 表示名の既定（GitHub の名前、無ければユーザー名） */
  display_name: string;
  /** ログインを許された理由 */
  access: "admin" | "allowlist" | "invite" | "org";
};

/** POST /api/auth/login・signup の応答 */
export type AuthResult = { user: UserOut; session: SessionInfo; next: string };

/** GET /api/auth/invite/{code}（使えないリンクは 404 invite_invalid） */
export type InviteInfo = {
  expires_at: string;
  remaining: number;
  invited_by: { display_name: string; role: Role; avatar_url: string | null } | null;
};

/** POST /api/auth/password/forgot。delivery: none は MAIL_PROVIDER=none（画面は「管理者に連絡」） */
export type ForgotResponse = { delivery: "email" | "none" | string };

/** GET /api/auth/password/reset/{token}（使えないリンクは 400 token_invalid） */
export type ResetInfo = { email: string | null; expires_at: string };

/** GET /api/me/sessions の 1 件（応答は { sessions: [...] }） */
export type SessionItem = {
  id: string;
  current: boolean;
  /** 「Chrome · macOS」の形 */
  device: string;
  user_agent: string | null;
  ip: string | null;
  remember: boolean;
  created_at: string;
  last_used_at: string;
  expires_at: string;
};

/** DELETE /api/me/sessions/{id}・revoke-others・revoke-all の応答 */
export type Revoked = { revoked: number; signed_out: boolean };

/** POST /api/me/github/link・refresh の応答。画面はここへ移る */
export type AuthorizeUrl = { authorize_url: string };

/** GET /api/admin/users の 1 件（応答は { users: [...] }） */
export type AdminUser = UserOut & { usage_today: number; disabled_at: string | null };

export type Actor = { id: string; display_name: string };

/** GET /api/admin/allowlist の 1 件（応答は { entries: [...] }） */
export type AllowlistEntry = {
  github_login: string;
  note: string | null;
  added_by: Actor | null;
  created_at: string;
};

/** GET /api/admin/invites の 1 件（応答は { invites: [...] }）・POST の応答 */
export type AdminInvite = {
  id: string;
  /** 画面の URL（{ALLOWED_ORIGINS[0]}/invite/<code>） */
  url: string;
  code: string;
  expires_at: string;
  max_uses: number;
  used_count: number;
  remaining: number;
  status: "active" | "expired" | "revoked" | "used_up";
  note: string | null;
  created_by: Actor | null;
  created_at: string;
};

/** POST /api/admin/users/{id}/password-reset の応答（画面に 1 度だけ出す） */
export type PasswordResetOut = {
  kind: "temp_password" | "reset_link";
  temp_password?: string | null;
  reset_url?: string | null;
  expires_at?: string | null;
};

// ── Phase 3: ジョブと生成（設計 5.3 節・7 節）。正本は apps/api/app/service/jobs.py（JobOut・QueueOut・
//    JobAccepted）・service/images.py（ImageOut）・service/server.py（ServerStatus）・router/jobs.py（JobList） ──

export type JobKind = "generate" | "edit" | "describe" | "translate" | "video";
export type JobStatus = "queued" | "running" | "done" | "failed" | "cancelled";
/** 失敗の理由（apps/api/app/db/enums.py の JobErrorKind）。画面の文言は lib/errors.ts */
export type JobErrorKind = "vram" | "timeout" | "server_stopped" | "server_restart" | "invalid" | "unknown";
export type TranslateTarget = "en" | "ja";

/** ジョブの条件（jobs.params）。種類によって使う項目が違う */
export type JobParams = {
  prompt?: string;
  /** 訳す前の日本語（翻訳ボタンで置き換えたとき） */
  prompt_ja?: string | null;
  negative_prompt?: string | null;
  size?: string;
  n?: number;
  steps?: number | null;
  cfg_scale?: number | null;
  seed?: number | null;
  /** 翻訳 */
  text?: string;
  target?: TranslateTarget;
  /** 編集・説明 */
  instruction?: string;
  method?: string;
  [key: string]: unknown;
};

/** 画像（ImageOut。ジョブの images・GET /api/images/{id}） */
export type ImageOut = {
  id: string;
  kind: "generated" | "edited" | "uploaded" | "mark" | "video";
  job_id: string | null;
  width: number;
  height: number;
  format?: string;
  bytes?: number;
  seed: number | null;
  index_in_job: number | null;
  seconds: number | null;
  prompt: string | null;
  prompt_ja?: string | null;
  size?: string | null;
  created_at?: string;
  file_url?: string;
  thumb_url?: string;
  favorite?: boolean;
  /** 動画の長さ（秒。kind=video だけ。#160） */
  duration?: number | null;
};

/** DELETE /api/jobs/{id}（#70）。images は一緒に消した画像の数 */
export type JobDeleted = { id: string; images: number };

/** 待ち・実行中のジョブの位置。position は前にあるジョブの数（実行中を含む。0 は実行中か次）、
 * eta_seconds はこのジョブが**終わるまで**の目安 */
export type QueuePosition = { position: number; eta_seconds: number };

/** ジョブ（JobOut。GET /api/jobs/{id}・SSE の job） */
export type Job = {
  id: string;
  kind: JobKind;
  status: JobStatus;
  params: JobParams;
  ref_image_ids: string[];
  /** 編集の元画像・延長の元の動画（#163） */
  source_image_id?: string | null;
  progress: { done: number; total: number };
  cancel_requested: boolean;
  error: { kind: JobErrorKind | string; message: string | null } | null;
  /** 説明文・訳文など（jobs.result）。訳文は result.text */
  result: { text?: string; [key: string]: unknown } | null;
  /** 生成・編集の結果（index_in_job の順） */
  images: ImageOut[];
  queue: QueuePosition | null;
  created_at: string;
  started_at: string | null;
  finished_at: string | null;
  seconds: number | null;
};

/** POST /api/jobs/generate・translate・{id}/retry の応答（201） */
export type JobAccepted = { job: Job; queue: QueuePosition };

/** GET /api/images/requests の 1 件（1 回のリクエスト = 1 つのジョブ）。数と縮小版は絞り込みに合う画像だけ */
export type LibraryRequest = {
  job_id: string;
  kind: JobKind;
  prompt: string | null;
  prompt_ja: string | null;
  size: string | null;
  count: number;
  favorite_count: number;
  created_at: string;
  latest_at: string;
  covers: Array<{ id: string; width: number; height: number; thumb_url: string }>;
};

export type LibraryRequestList = { items: LibraryRequest[]; next_cursor: string | null };

/** GET /api/jobs?status=&kind=&limit=&cursor= */
export type JobList = { items: Job[]; next_cursor: string | null };

/** 待ち行列の 1 件（QueueItem）。ほかの人のジョブは kind・status・eta_seconds だけ（job_id は null） */
export type QueueItem = {
  /** 前にあるジョブの数（0 が実行中か、次） */
  position: number;
  kind: JobKind;
  status: "queued" | "running";
  /** このジョブ自身の目安（実行中なら残り） */
  eta_seconds: number;
  mine: boolean;
  job_id: string | null;
};

/** GET /api/jobs/queue・SSE の queue（QueueOut） */
export type QueueState = {
  length: number;
  /** 行列が空になるまでの目安（秒） */
  eta_seconds: number;
  items: QueueItem[];
};

export type ServerState = "ready" | "loading" | "stopped";

/** モデル種別ごとにできること（#92。正本は apps/api/app/service/server.py の ModelCapabilities） */
export type ModelCapabilities = {
  model_type: "qwen" | "minimax" | "minimax-video";
  /** モデル種別の名前（Qwen-Image-2.1・MiniMax-H3-Image） */
  name: string;
  served_model: string;
  /** 説明文・翻訳（text encoder に文章を作らせる）。MiniMax-H3-Image は false */
  text_generation: boolean;
  negative_prompt: boolean;
  /** ステップ数・CFG を変えられるか。MiniMax-H3-Image は 6 ステップ・CFG なしで固定 */
  adjustable_sampling: boolean;
  /** プロンプトで参考画像を指す書き方。ordinal: the first image、picture: <Picture 1> */
  ref_style: "ordinal" | "picture";
  license_name: string;
  license_url: string;
  /** 作るもの。image は画像の生成・編集、video は動画（音声つき）の生成（MiniMax-H3。#160） */
  output?: "image" | "video";
};

/** GET /api/server/status */
export type ServerStatus = {
  state: ServerState;
  /** qwen / minimax / minimax-video（server.json が無ければ null） */
  model_type: "qwen" | "minimax" | "minimax-video" | null;
  /** turbo / uc / h3 / h3v（server.json が無ければ null） */
  model: string | null;
  /** 「Turbo 版」など */
  model_label: string | null;
  quant: string | null;
  offload: string | null;
  started: string | null;
  served_models: string[] | null;
  queue_length: number;
  /** 生成の既定値（モデルが分からなければ Turbo の値） */
  defaults: { steps: number; cfg_scale: number };
  /** 動いているモデル種別のできること（モデルが分からなければ Qwen-Image-2.1） */
  capabilities: ModelCapabilities;
};

// ── Phase 4: 編集・説明・ライブラリ・設定（設計 7 節）。正本は apps/api/app/router/images.py・jobs.py・me.py、
//    app/service/library.py（ImageListItem・ImageDetail・LineageOut・DescriptionOut） ──

export type EditMethod = "whole" | "mark";

/** ライブラリの一覧の 1 件（ImageListItem。縮小版だけ） */
export type LibraryListItem = {
  id: string;
  kind: ImageOut["kind"];
  width: number;
  height: number;
  size: string | null;
  seed: number | null;
  prompt: string | null;
  prompt_ja: string | null;
  edit_method: EditMethod | string | null;
  parent_image_id: string | null;
  favorite: boolean;
  created_at: string;
  thumb_url: string;
  /** 動画の長さ（秒。kind=video だけ） */
  duration?: number | null;
  description_count?: number;
  description_excerpt?: string | null;
};

/** 画像の詳細（ImageDetail = ImageOut ＋ Phase 4 の項目。GET /api/images/{id}） */
export type LibraryImage = ImageOut & {
  sha256?: string;
  negative_prompt?: string | null;
  steps?: number | null;
  cfg_scale?: number | null;
  /** 編集の結果だけ（whole / mark と利用者の指示。送ったプロンプトは prompt） */
  edit_method?: EditMethod | string | null;
  edit_instruction?: string | null;
  /** 編集の元（系譜） */
  parent_image_id?: string | null;
  /** 作ったモデル（#92 より前の画像とアップロードは null）。model_label は表示用の名前 */
  model?: string | null;
  model_type?: "qwen" | "minimax" | null;
  model_label?: string | null;
  favorite?: boolean;
  /** 生成に渡した参考画像（渡した順） */
  ref_image_ids?: string[];
  /** 印で編集した結果の印の画像（kind=mark） */
  mark_image_id?: string | null;
  /** 説明文（新しい順） */
  descriptions?: Description[];
};

/** GET /api/images?q=&kind=&from=&to=&size=&favorite=&cursor=&limit= */
export type ImageList = { items: LibraryListItem[]; next_cursor: string | null };

/** GET /api/images/{id}/lineage。親（編集の元）と子（この画像を元にした編集。古い順） */
export type Lineage = { image: LibraryListItem; parent: LibraryListItem | null; children: LibraryListItem[] };

/** 説明文（DescriptionOut） */
export type Description = {
  id: string;
  image_id: string;
  job_id: string | null;
  /** 同じ説明文を共有する画像（まとめて説明したとき） */
  image_ids?: string[];
  prompt: string | null;
  text: string;
  max_tokens: number | null;
  temperature: number | null;
  truncated: boolean;
  usage?: { prompt_tokens?: number; completion_tokens?: number; total_tokens?: number } | null;
  created_at: string;
};

/** 編集のジョブ（JobOut に元画像と印の id が付く） */
export type EditJob = Job & { source_image_id?: string | null; mark_image_id?: string | null };

/** 受付の注意（編集の mark_not_circled・mark_ignored） */
export type JobWarning = { kind: string; message: string };

/** 編集・説明の受付の応答（JobAccepted ＋ warnings） */
export type JobAcceptedWithWarnings = JobAccepted & { warnings?: JobWarning[] };

/** POST /api/images/upload の応答 */
export type UploadResult = { images: ImageOut[] };

/** GET・PUT /api/me/settings（中身の形は画面が決める。app/(app)/settings/_lib/settings.ts） */
export type SettingsEnvelope = { settings: Record<string, unknown> };
