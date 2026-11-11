// アプリのアイコンの形（#76）。散らばった淡いピクセルが濃くなりながら集まり、なめらかな筆跡になる。
// ノイズから絵を起こす拡散モデルの流れを表す。
//
// 画面内のロゴ（icons.tsx の LogoMark）と、favicon・ホーム画面のアイコンを作るスクリプト
// （scripts/build-icons.mjs）の両方がここを読む。形を変えたら `pnpm icons` で画像を作り直す。
// スクリプトは Node が型を外して直接読むので、型の注釈以外の TypeScript 構文（enum など）は使わない。

/** 座標は 100×100 の中。tone は色の種類（ink: 文字の色、accent: アクセント） */
export type LogoPixel = { x: number; y: number; size: number; tone: "ink" | "accent"; opacity?: number };
export type LogoShape = { pixels: LogoPixel[]; stroke: { d: string; width: number } };

/** 画像にするときの色。Web UI の --rail 寄りの地・--ink・--accent と同じ */
export const LOGO_COLORS = { page: "#0e0f11", tile: "#191b1f", ink: "#eceef1", accent: "#9db2ff" };

/** 40px 以上で使う形。ピクセルが 5 つ */
export const LOGO_FULL: LogoShape = {
  pixels: [
    { x: 12, y: 84, size: 5, tone: "ink", opacity: 0.35 },
    { x: 13, y: 67, size: 6, tone: "ink", opacity: 0.55 },
    { x: 26, y: 80, size: 7, tone: "ink" },
    { x: 24, y: 63, size: 9, tone: "accent", opacity: 0.7 },
    { x: 36, y: 51, size: 11, tone: "accent" },
  ],
  stroke: { d: "M56 46 C64 38 72 28 84 18", width: 13 },
};

/** 16〜32px で使う形。細かいピクセルは潰れるので 2 つに減らし、線を太くする */
export const LOGO_SMALL: LogoShape = {
  pixels: [
    { x: 14, y: 76, size: 10, tone: "ink" },
    { x: 32, y: 54, size: 15, tone: "accent" },
  ],
  stroke: { d: "M58 46 C66 38 74 28 84 18", width: 16 },
};

/** ピクセルの角の丸み */
export function pixelRadius(size: number): number {
  return Math.max(1, Math.round(size * 0.14 * 10) / 10);
}

/**
 * アイコンを SVG の文字列にする（画像を作るスクリプト用）。
 * - tile: "rounded" は角丸の地、"square" は角なしの地（iOS・maskable は OS が角を丸める）
 * - scale: 地に対する形の大きさ。maskable は外周が切られるので小さくする
 */
export function logoSvg({
  shape,
  size,
  tile,
  scale = 1,
}: {
  shape: LogoShape;
  size: number;
  tile: "rounded" | "square";
  scale?: number;
}): string {
  const c = LOGO_COLORS;
  const bg =
    tile === "rounded"
      ? `<rect width="100" height="100" rx="22" fill="${c.tile}"/>`
      : `<rect width="100" height="100" fill="${c.tile}"/>`;
  const pixels = shape.pixels
    .map((p) => {
      const opacity = p.opacity === undefined ? "" : ` fill-opacity="${p.opacity}"`;
      const fill = p.tone === "accent" ? c.accent : c.ink;
      return `<rect x="${p.x}" y="${p.y}" width="${p.size}" height="${p.size}" rx="${pixelRadius(p.size)}" fill="${fill}"${opacity}/>`;
    })
    .join("");
  const stroke = `<path d="${shape.stroke.d}" fill="none" stroke="${c.accent}" stroke-width="${shape.stroke.width}" stroke-linecap="round"/>`;
  const mark = scale === 1 ? pixels + stroke : `<g transform="translate(50 50) scale(${scale}) translate(-50 -50)">${pixels}${stroke}</g>`;
  return `<svg xmlns="http://www.w3.org/2000/svg" width="${size}" height="${size}" viewBox="0 0 100 100">${bg}${mark}</svg>`;
}
