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

/**
 * GET /api/me。いまの Backend（最小版）が返すのは user の id・display_name・role と session.expires_at だけ。
 * ? の付いた項目は設計 7 節に沿った予定で、Phase 2 の担当が Backend に合わせて確定させる。
 */
export type Me = {
  user: {
    id: string;
    display_name: string;
    role: Role;
    email?: string | null;
    github_login?: string | null;
    github_avatar_url?: string | null;
    has_password?: boolean;
  };
  session: {
    /** ISO 8601。期限 5 分前に画面が延長を促す */
    expires_at: string;
    id?: string;
    remember?: boolean;
  };
  usage?: {
    today: number;
    week: number;
    daily_limit: number | null;
    weekly_limit: number | null;
  };
};
