// Renders the website's icons and share image from the sources in this
// folder into site/public/, with the Chrome installed on this machine
// (Playwright drives it). The results are committed, so the website's build
// never needs a browser: run `pnpm site:images` after changing a source.
//
// - icon.svg: the rounded tile. The favicon, the page's logo, and the
//   "any" app icons.
// - icon-full-bleed.svg: the same glyph inside the 80% safe zone of a
//   square, for the places that cut their own shape: Apple's home screen,
//   Android's maskable icon and the Windows tile.
// - og-image.html: the 1200 by 630 share image.
import { copyFileSync, readFileSync, writeFileSync } from "node:fs";
import { join } from "node:path";
import { pathToFileURL } from "node:url";
import { chromium, type Page } from "playwright-core";

const here = import.meta.dirname;
const out = join(here, "..", "public");

/** Each PNG to make: its file, its source and its size in pixels. */
const icons: readonly { file: string; source: string; size: number }[] = [
  { file: "favicon-16x16.png", source: "icon.svg", size: 16 },
  { file: "favicon-32x32.png", source: "icon.svg", size: 32 },
  { file: "favicon-48x48.png", source: "icon.svg", size: 48 },
  { file: "icon-192.png", source: "icon.svg", size: 192 },
  { file: "icon-512.png", source: "icon.svg", size: 512 },
  { file: "icon-maskable-512.png", source: "icon-full-bleed.svg", size: 512 },
  { file: "apple-touch-icon.png", source: "icon-full-bleed.svg", size: 180 },
  { file: "mstile-150x150.png", source: "icon-full-bleed.svg", size: 150 },
];

async function renderSvg(
  page: Page,
  source: string,
  size: number,
): Promise<Buffer> {
  const svg = readFileSync(join(here, source), "utf8");
  await page.setViewportSize({ width: size, height: size });
  await page.setContent(
    `<style>html,body{margin:0;background:transparent}img{display:block}</style>` +
      `<img width="${String(size)}" height="${String(size)}" src="data:image/svg+xml;base64,${Buffer.from(svg).toString("base64")}">`,
  );
  return page.screenshot({ omitBackground: true, type: "png" });
}

/** An .ico holding PNGs, as every browser since IE Vista reads. */
function ico(images: readonly { size: number; png: Buffer }[]): Buffer {
  const header = Buffer.alloc(6 + 16 * images.length);
  header.writeUInt16LE(0, 0);
  header.writeUInt16LE(1, 2);
  header.writeUInt16LE(images.length, 4);
  let offset = header.length;
  images.forEach(({ size, png }, i) => {
    const entry = 6 + 16 * i;
    header.writeUInt8(size >= 256 ? 0 : size, entry);
    header.writeUInt8(size >= 256 ? 0 : size, entry + 1);
    header.writeUInt8(0, entry + 2);
    header.writeUInt8(0, entry + 3);
    header.writeUInt16LE(1, entry + 4);
    header.writeUInt16LE(32, entry + 6);
    header.writeUInt32LE(png.length, entry + 8);
    header.writeUInt32LE(offset, entry + 12);
    offset += png.length;
  });
  return Buffer.concat([header, ...images.map(({ png }) => png)]);
}

const browser = await chromium.launch({ channel: "chrome" });
try {
  const page = await browser.newPage({ deviceScaleFactor: 1 });
  const favicons: { size: number; png: Buffer }[] = [];
  for (const { file, source, size } of icons) {
    const png = await renderSvg(page, source, size);
    writeFileSync(join(out, file), png);
    if (file.startsWith("favicon-")) favicons.push({ size, png });
  }
  writeFileSync(join(out, "favicon.ico"), ico(favicons));
  copyFileSync(join(here, "icon.svg"), join(out, "icon.svg"));

  await page.setViewportSize({ width: 1200, height: 630 });
  await page.goto(pathToFileURL(join(here, "og-image.html")).href, {
    waitUntil: "networkidle",
  });
  await page.evaluate("document.fonts.ready");
  await page.screenshot({ path: join(out, "og-image.png"), type: "png" });
} finally {
  await browser.close();
}
console.log(`Rendered the icons and share image into ${out}`);
