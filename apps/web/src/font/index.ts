import localFont from "next/font/local";

// 英数字（Montserrat）と数値（JetBrains Mono）は next/font/local で読む。
// next/font/local は unicode-range を指定できないので、latin のファイルだけを使う。
// latin 以外の文字は globals.css の指定順で BIZ UDPゴシック（./fonts.css）に落ちる。
// adjustFontFallback は切る（Arial の代替が BIZ UDPゴシックより前に入り、和文の前に
// 割り込むのを避けて、mocks と同じ font-family の並びにするため）。

export const montserrat = localFont({
  src: [
    { path: "./montserrat-latin-400-normal.woff2", weight: "400", style: "normal" },
    { path: "./montserrat-latin-500-normal.woff2", weight: "500", style: "normal" },
    { path: "./montserrat-latin-600-normal.woff2", weight: "600", style: "normal" },
  ],
  variable: "--font-montserrat",
  display: "swap",
  adjustFontFallback: false,
});

export const jetbrainsMono = localFont({
  src: [{ path: "./jetbrains-mono-latin-400-normal.woff2", weight: "400", style: "normal" }],
  variable: "--font-jetbrains-mono",
  display: "swap",
  preload: false,
  adjustFontFallback: false,
});
