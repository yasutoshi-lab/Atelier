import type { MetadataRoute } from "next";
import { LOGO_COLORS } from "@/components/shell/logo-shape";

// ホーム画面に追加したときの名前とアイコン（#76）。PNG は scripts/build-icons.mjs が作る。
export default function manifest(): MetadataRoute.Manifest {
  return {
    name: "Atelier-with-Qwen",
    short_name: "Atelier-with-Qwen",
    start_url: "/",
    display: "standalone",
    background_color: LOGO_COLORS.page,
    theme_color: LOGO_COLORS.page,
    icons: [
      { src: "/icon-192.png", sizes: "192x192", type: "image/png", purpose: "any" },
      { src: "/icon-512.png", sizes: "512x512", type: "image/png", purpose: "any" },
      { src: "/icon-maskable-512.png", sizes: "512x512", type: "image/png", purpose: "maskable" },
    ],
  };
}
