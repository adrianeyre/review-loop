// Checks the built website (site/dist/) against WCAG 2.2 AA with axe-core, in
// the Chrome installed on this machine (Playwright drives it):
// `pnpm site:a11y`, which builds the site first. Pull requests run it too
// (.github/workflows/checks.yml).
//
// It opens the page in light and dark mode, each at 320 and 1280 pixels wide,
// and runs axe-core on the page, on the open phone menu and on every dialog.
// Any violation fails it. axe-core can't judge text over a gradient, so the
// text in `gradientText` is measured from the pixels behind it instead.
//
// It covers only part of WCAG: keyboard use, focus and reflow still need
// checking by hand.
/// <reference lib="dom" />
import { join } from "node:path";
import axe from "axe-core";
import { chromium, type Locator, type Page } from "playwright-core";
import { preview } from "vite";

const widths = [320, 1280] as const;
const colourSchemes = ["light", "dark"] as const;

/** Every WCAG 2.2 rule at levels A and AA. */
const axeOptions: axe.RunOptions = {
  runOnly: ["wcag2a", "wcag2aa", "wcag21a", "wcag21aa", "wcag22aa"],
  // axe-core leaves this one off unless it's asked for by name.
  rules: { "target-size": { enabled: true } },
  resultTypes: ["violations"],
};

/** What holds text on a gradient. All of its text needs `minimumContrast`. */
const gradientText = [".cta-inner", ".pipeline-number"] as const;

/** WCAG 1.4.3's contrast for text that isn't large. */
const minimumContrast = 4.5;

/** Runs axe-core on what `page` shows now: a line for each failing element. */
async function axeProblems(page: Page): Promise<string[]> {
  const { violations } = await page.evaluate(
    (options) =>
      (window as unknown as { axe: typeof axe }).axe.run(document, options),
    axeOptions,
  );
  return violations.flatMap(({ id, help, nodes }) =>
    nodes.map(
      ({ target, failureSummary }) =>
        `${id}: ${help}\n    ${target.join(" ")}\n    ${(failureSummary ?? "").replaceAll("\n", "\n    ")}`,
    ),
  );
}

interface TextContrast {
  readonly text: string;
  readonly contrast: number;
}

/**
 * The contrast of each piece of text in `element` with the worst pixel
 * behind it: the element is pictured without its text and icons, so
 * gradients, glows and patterns all count.
 */
async function textContrast(element: Locator): Promise<TextContrast[]> {
  const picture = await element.screenshot({
    // The sticky header and footer bar would cover part of it.
    style: `
      * { color: transparent !important; }
      svg, .site-header, .legal-bar { visibility: hidden !important; }
    `,
  });
  return element.evaluate(async (root, png) => {
    const luminance = (rgb: readonly number[]): number => {
      const [r = 0, g = 0, b = 0] = rgb.map((value) => {
        const channel = value / 255;
        return channel <= 0.04045
          ? channel / 12.92
          : ((channel + 0.055) / 1.055) ** 2.4;
      });
      return 0.2126 * r + 0.7152 * g + 0.0722 * b;
    };

    const image = new Image();
    image.src = `data:image/png;base64,${png}`;
    await image.decode();
    const canvas = document.createElement("canvas");
    canvas.width = image.width;
    canvas.height = image.height;
    const context = canvas.getContext("2d");
    if (context === null) throw new Error("No canvas to read pixels from.");

    /** The luminance of any opaque CSS colour, painted to read it. */
    const luminanceOf = (colour: string): number => {
      context.fillStyle = colour;
      context.fillRect(0, 0, 1, 1);
      return luminance([...context.getImageData(0, 0, 1, 1).data]);
    };

    const origin = root.getBoundingClientRect();
    const results: { text: string; contrast: number }[] = [];
    const walker = document.createTreeWalker(root, NodeFilter.SHOW_TEXT);
    while (walker.nextNode()) {
      const node = walker.currentNode;
      const text = (node.textContent ?? "").trim().replaceAll(/\s+/g, " ");
      if (text === "" || node.parentElement === null) continue;
      const foreground = luminanceOf(
        getComputedStyle(node.parentElement).color,
      );
      context.drawImage(image, 0, 0);
      const range = document.createRange();
      range.selectNodeContents(node);
      let contrast = Infinity;
      for (const line of range.getClientRects()) {
        if (line.width < 1 || line.height < 1) continue;
        const { data } = context.getImageData(
          Math.floor(line.left - origin.left),
          Math.floor(line.top - origin.top),
          Math.ceil(line.width),
          Math.ceil(line.height),
        );
        for (let i = 0; i < data.length; i += 4) {
          const background = luminance([...data.subarray(i, i + 3)]);
          contrast = Math.min(
            contrast,
            (Math.max(foreground, background) + 0.05) /
              (Math.min(foreground, background) + 0.05),
          );
        }
      }
      // Infinity, for text that isn't shown, can't be sent back as JSON.
      if (Number.isFinite(contrast)) results.push({ text, contrast });
    }
    return results;
  }, picture.toString("base64"));
}

/** Measures the text on gradients, with each link in it hovered as well. */
async function contrastProblems(page: Page): Promise<string[]> {
  const problems: string[] = [];
  const measure = async (element: Locator, name: string) => {
    const results = await textContrast(element);
    if (results.length === 0) problems.push(`${name}: found no text to check`);
    for (const { text, contrast } of results) {
      if (contrast >= minimumContrast) continue;
      problems.push(
        `gradient contrast: “${text}” in ${name} is ${contrast.toFixed(2)}:1, below ${String(minimumContrast)}:1`,
      );
    }
  };
  for (const selector of gradientText) {
    const elements = await page.locator(selector).all();
    if (elements.length === 0) problems.push(`${selector}: not on the page`);
    for (const element of elements) {
      await measure(element, selector);
      for (const link of await element.locator("a").all()) {
        await link.hover();
        await measure(link, `${selector}, hovered`);
      }
      await page.mouse.move(0, 0);
    }
  }
  return problems;
}

/** Checks the page, then the phone menu and each dialog, opened in turn. */
async function checkPage(page: Page): Promise<string[]> {
  const problems = await axeProblems(page);
  const add = (where: string, found: readonly string[]) => {
    problems.push(...found.map((problem) => `${where}: ${problem}`));
  };

  const menu = page.locator(".menu-toggle");
  if (await menu.isVisible()) {
    await menu.click();
    add("menu open", await axeProblems(page));
    await menu.click();
  }

  const openers = await page.locator(".legal-bar [aria-haspopup]").all();
  if (openers.length === 0) problems.push("No dialogs found to check.");
  for (const opener of openers) {
    const name = (await opener.innerText()).trim();
    await opener.click();
    add(`“${name}” dialog open`, await axeProblems(page));
    await page.keyboard.press("Escape");
  }

  problems.push(...(await contrastProblems(page)));
  return problems;
}

const server = await preview({
  configFile: false,
  root: import.meta.dirname,
  build: { outDir: join(import.meta.dirname, "dist") },
  logLevel: "warn",
});
const url = server.resolvedUrls?.local[0];
if (url === undefined) throw new Error("The site's preview has no address.");

let failures = 0;
try {
  const browser = await chromium.launch({ channel: "chrome" });
  try {
    for (const colorScheme of colourSchemes) {
      for (const width of widths) {
        const page = await browser.newPage({
          colorScheme,
          viewport: { width, height: 900 },
        });
        await page.goto(url, { waitUntil: "networkidle" });
        await page.evaluate("document.fonts.ready");
        // Not addScriptTag, so a Content-Security-Policy couldn't stop it.
        await page.evaluate(axe.source);
        // Everything at rest: no fade is caught halfway.
        await page.addStyleTag({
          content:
            "*, *::before, *::after { animation: none !important; transition: none !important; }",
        });
        // The hero demo holds its last frame, so every run sees the same page.
        await page.locator("[data-pause-motion]").click();
        const problems = await checkPage(page);
        await page.close();
        failures += problems.length;
        console.log(
          `${problems.length === 0 ? "✓" : "✗"} ${colorScheme}, ${String(width)}px`,
        );
        for (const problem of problems) console.error(`  ${problem}`);
      }
    }
  } finally {
    await browser.close();
  }
} finally {
  await server.close();
}

if (failures > 0) {
  console.error(
    `\n${String(failures)} accessibility problem${failures === 1 ? "" : "s"} found.`,
  );
  process.exitCode = 1;
} else {
  console.log("No accessibility problems found (WCAG 2.2 AA).");
}
