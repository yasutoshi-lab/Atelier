import { dirname, join } from "node:path";
import { fileURLToPath } from "node:url";
import type { NextConfig } from "next";

// Backend（apps/api）の場所。ブラウザからは常に自分のオリジンの /api/* を叩き、
// Next.js が中継する（doc/design/app-architecture.md 4.3 節）。
// rewrites は next build のときに評価されて .next/routes-manifest.json に焼き込まれる。
// 中継先を変えるときは build し直す（docker/Dockerfile.web は build 引数 API_ORIGIN で渡す）。
const apiOrigin = process.env.API_ORIGIN ?? "http://127.0.0.1:8000";

// next dev は、localhost 以外のホスト名から開いた画面に開発用の資源（JS・HMR）を渡さない。
// そのままだと LAN の IP（http://192.168.x.x:3000）から開いたときに画面が動かず、ボタンも反応しない。
// ALLOWED_ORIGINS（scripts/config.mjs が LAN の IP と .config の origins を足す）のホスト名を許す。
// next start（start:local・container）には効かない設定なので、本番の挙動は変わらない。
function devOriginHosts(allowedOrigins: string | undefined): string[] {
  const hosts = new Set<string>();
  for (const origin of (allowedOrigins ?? "").split(",")) {
    try {
      hosts.add(new URL(origin.trim()).hostname);
    } catch {
      // URL でないものは飛ばす
    }
  }
  return [...hosts];
}

const nextConfig: NextConfig = {
  allowedDevOrigins: devOriginHosts(process.env.ALLOWED_ORIGINS),
  // e2e（e2e/run*.mjs が E2E_NEXT_DEV=1 を付けて next dev を起こす）では、開発用ボタン（N）を出さない。
  // ボタンの位置は .next/dev/cache/next-devtools-config.json に残り、同じ apps/web の next dev で共有される。
  // 手元の dev で右下へ動かすと、モバイルのタブバーの「アカウント」に重なってタップを奪う。エラーの表示は出る
  devIndicators: process.env.E2E_NEXT_DEV === "1" ? false : undefined,
  // コンテナ（docker/Dockerfile.web）は .next/standalone の server.js で動かす（NEXT_OUTPUT=standalone で build）。
  // 常に standalone にすると、start:local の next start が「standalone では動かない」と警告するので分ける。
  // pnpm のワークスペースなので、依存の追跡はリポジトリのルートから行う
  output: process.env.NEXT_OUTPUT === "standalone" ? "standalone" : undefined,
  outputFileTracingRoot: join(dirname(fileURLToPath(import.meta.url)), "../.."),
  async rewrites() {
    return [
      {
        source: "/api/:path*",
        destination: `${apiOrigin}/api/:path*`,
      },
    ];
  },
};

export default nextConfig;
