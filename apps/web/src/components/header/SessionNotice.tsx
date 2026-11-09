"use client";

// ログインの期限が近いときの帯（画面の最上部。mocks/pc/08・mobile/07）。
// ■ 担当: Phase 2。/api/me の session.expires_at が 5 分以内なら
//   <Notice variant="banner" tone="warn" action={<Button variant="primary" size="sm">続ける</Button>}>
//   を出し、「続ける」で POST /api/auth/extend → mutate(ME_KEY)。いまは何も出さない。

export function SessionNotice() {
  return null;
}
