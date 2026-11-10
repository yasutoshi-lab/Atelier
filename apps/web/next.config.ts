import { dirname, join } from "node:path";
import { fileURLToPath } from "node:url";
import type { NextConfig } from "next";

// Backend（apps/api）の場所。ブラウザからは常に自分のオリジンの /api/* を叩き、
// Next.js が中継する（doc/design/app-architecture.md 4.3 節）。
// rewrites は next build のときに評価されて .next/routes-manifest.json に焼き込まれる。
// 中継先を変えるときは build し直す（docker/Dockerfile.web は build 引数 API_ORIGIN で渡す）。
const apiOrigin = process.env.API_ORIGIN ?? "http://127.0.0.1:8000";

const nextConfig: NextConfig = {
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
