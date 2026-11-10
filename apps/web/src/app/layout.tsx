import type { Metadata, Viewport } from "next";
import { jetbrainsMono, montserrat } from "@/font";
import { SWRProvider } from "@/lib/swr";
import "@/font/fonts.css";
import "./globals.css";
import "@/styles/utilities.css";

export const metadata: Metadata = {
  title: { default: "Atelier with Qwen", template: "%s — Atelier" },
};

export const viewport: Viewport = {
  themeColor: "#0e0f11",
  // ノッチ・ホームバーの安全領域を env(safe-area-inset-*) で避けるため
  viewportFit: "cover",
};

// 画面の構成: (auth) はログイン不要の 1 段組み、(app) はアイコン列・タブバー付き（README 参照）。
export default function RootLayout({ children }: LayoutProps<"/">) {
  return (
    <html lang="ja" className={`${montserrat.variable} ${jetbrainsMono.variable}`}>
      <body>
        <SWRProvider>{children}</SWRProvider>
      </body>
    </html>
  );
}
