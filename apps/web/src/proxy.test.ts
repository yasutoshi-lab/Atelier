// @vitest-environment node
// 文書（proxy.md）は unstable_doesProxyMatch と書くが、16.4.5 の実体は旧名の unstable_doesMiddlewareMatch だけ
import {
  getRedirectUrl,
  isRewrite,
  unstable_doesMiddlewareMatch as doesProxyMatch,
} from "next/experimental/testing/server";
import { NextRequest } from "next/server";
import { describe, expect, it } from "vitest";
import { config, proxy } from "./proxy";

const ORIGIN = "http://localhost:3000";

function request(path: string, cookie?: string) {
  return new NextRequest(`${ORIGIN}${path}`, cookie ? { headers: { cookie } } : undefined);
}

describe("proxy", () => {
  it("Cookie が無ければ (app) の画面から /login?next= へ 307", () => {
    const res = proxy(request("/"));
    expect(res.status).toBe(307);
    expect(getRedirectUrl(res)).toBe(`${ORIGIN}/login?next=%2F`);
  });

  it("元のパスとクエリを next に入れる", () => {
    const res = proxy(request("/edit?image=abc"));
    expect(getRedirectUrl(res)).toBe(`${ORIGIN}/login?next=%2Fedit%3Fimage%3Dabc`);
  });

  it("Cookie があれば通す（本物の判定は Backend）", () => {
    const res = proxy(request("/jobs", "atelier_session=xyz"));
    expect(getRedirectUrl(res)).toBeNull();
    expect(isRewrite(res)).toBe(false);
  });

  it("ログイン系の画面は Cookie が無くても通す", () => {
    for (const path of ["/login", "/signup", "/invite/c0de", "/password/forgot", "/password/reset/t0ken"]) {
      expect(getRedirectUrl(proxy(request(path)))).toBeNull();
    }
  });

  it("matcher: /api・_next・静的ファイルでは動かない", () => {
    const nextConfig = {};
    expect(doesProxyMatch({ config, nextConfig, url: "/" })).toBe(true);
    expect(doesProxyMatch({ config, nextConfig, url: "/library" })).toBe(true);
    expect(doesProxyMatch({ config, nextConfig, url: "/api/me" })).toBe(false);
    expect(doesProxyMatch({ config, nextConfig, url: "/_next/static/chunks/a.js" })).toBe(false);
    expect(doesProxyMatch({ config, nextConfig, url: "/favicon.ico" })).toBe(false);
  });
});
