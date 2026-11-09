import type { NextConfig } from "next";

// Backend（apps/api）の場所。ブラウザからは常に自分のオリジンの /api/* を叩き、
// Next.js が中継する（doc/design/app-architecture.md 4.3 節）。
const apiOrigin = process.env.API_ORIGIN ?? "http://127.0.0.1:8000";

const nextConfig: NextConfig = {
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
