// アプリのアイコン（#76）を src/components/shell/logo-shape.ts の形から作り直す。`pnpm icons` で動かす。
//
// 作るもの
// - src/app/icon.svg          ブラウザのタブ（小さいサイズ用の形）
// - src/app/favicon.ico       SVG を読まないブラウザ用（16・32・48px）
// - src/app/apple-icon.png    iOS のホーム画面（180px。角は OS が丸めるので四角い地）
// - public/icon-192.png       Web App Manifest（src/app/manifest.ts）
// - public/icon-512.png
// - public/icon-maskable-512.png  Android のホーム画面。外周が切られるので形を小さくする
// - ../../doc/assets/icon.svg README の先頭
//
// PNG は端末の Google Chrome（e2e と同じ。Playwright のブラウザはダウンロードしない）で描く。

import { mkdir, writeFile } from "node:fs/promises";
import { dirname, join } from "node:path";
import { fileURLToPath } from "node:url";
import { chromium } from "@playwright/test";
import { LOGO_FULL, LOGO_SMALL, logoSvg } from "../src/components/shell/logo-shape.ts";

const web = join(dirname(fileURLToPath(import.meta.url)), "..");
const out = (p) => join(web, p);

// maskable は中央の直径 80% の円だけが必ず見える。形がその中に収まる大きさ
const MASKABLE_SCALE = 0.72;

async function save(path, data) {
  await mkdir(dirname(path), { recursive: true });
  await writeFile(path, data);
  console.log(`wrote ${path}`);
}

/** PNG を並べただけの ICO（Vista 以降のブラウザ・OS が読める） */
function ico(images) {
  const header = Buffer.alloc(6);
  header.writeUInt16LE(0, 0); // 予約
  header.writeUInt16LE(1, 2); // 1 = アイコン
  header.writeUInt16LE(images.length, 4);
  let offset = 6 + 16 * images.length;
  const entries = images.map(({ size, png }) => {
    const e = Buffer.alloc(16);
    e.writeUInt8(size >= 256 ? 0 : size, 0);
    e.writeUInt8(size >= 256 ? 0 : size, 1);
    e.writeUInt16LE(1, 4); // カラープレーン
    e.writeUInt16LE(32, 6); // ビット深度
    e.writeUInt32LE(png.length, 8);
    e.writeUInt32LE(offset, 12);
    offset += png.length;
    return e;
  });
  return Buffer.concat([header, ...entries, ...images.map((i) => i.png)]);
}

const browser = await chromium.launch({ channel: "chrome" });
try {
  const page = await browser.newPage({ deviceScaleFactor: 1 });
  const render = async (svg, size) => {
    await page.setViewportSize({ width: size, height: size });
    await page.setContent(`<!doctype html><body style="margin:0">${svg}</body>`);
    return page.locator("svg").screenshot({ omitBackground: true });
  };

  await save(out("src/app/icon.svg"), logoSvg({ shape: LOGO_SMALL, size: 32, tile: "rounded" }) + "\n");
  await save(out("../../doc/assets/icon.svg"), logoSvg({ shape: LOGO_FULL, size: 128, tile: "rounded" }) + "\n");

  const favicons = [];
  for (const size of [16, 32, 48]) {
    favicons.push({ size, png: await render(logoSvg({ shape: LOGO_SMALL, size, tile: "rounded" }), size) });
  }
  await save(out("src/app/favicon.ico"), ico(favicons));

  await save(out("src/app/apple-icon.png"), await render(logoSvg({ shape: LOGO_FULL, size: 180, tile: "square" }), 180));
  for (const size of [192, 512]) {
    await save(out(`public/icon-${size}.png`), await render(logoSvg({ shape: LOGO_FULL, size, tile: "rounded" }), size));
  }
  await save(
    out("public/icon-maskable-512.png"),
    await render(logoSvg({ shape: LOGO_FULL, size: 512, tile: "square", scale: MASKABLE_SCALE }), 512),
  );
} finally {
  await browser.close();
}
