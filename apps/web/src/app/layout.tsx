import type { Metadata } from "next";
import { jetbrainsMono, montserrat } from "@/font";
import "@/font/fonts.css";
import "./globals.css";

export const metadata: Metadata = {
  title: "Atelier with Qwen",
};

export default function RootLayout({ children }: LayoutProps<"/">) {
  return (
    <html lang="ja" className={`${montserrat.variable} ${jetbrainsMono.variable}`}>
      <body>{children}</body>
    </html>
  );
}
