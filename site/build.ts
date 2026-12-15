// Builds the project website (GitHub Pages) in `site/dist/` with Vite: the
// page, its stylesheet and fonts from `site/`, and its one script, which
// adds the copy buttons and the phone menu and mounts the product demos
// (React, on the Stageshow kit vendored in `site/stageshow/`). The brand
// icon, share image and other static files come from `site/public/`.
// `.github/workflows/pages.yml` runs it and publishes `site/dist/`. Run it
// yourself with `pnpm site:build`, then serve `site/dist/`
// (`pnpm site:preview`); `pnpm site:dev` serves the page as you edit it.
// The files for search engines (the sitemap, `robots.txt`, `llms.txt`) and
// the page's structured data come from `site/seo.ts`.
//
// The website lives outside `.claude/skills/review-loop/`, so installing
// the skill (copying that folder) never brings any of it along.
import {
  cpSync,
  existsSync,
  mkdtempSync,
  readFileSync,
  rmSync,
  writeFileSync,
} from "node:fs";
import { tmpdir } from "node:os";
import { join } from "node:path";
import react from "@vitejs/plugin-react";
import { marked } from "marked";
import { build, createServer, preview, type InlineConfig } from "vite";
import { llmsTxt, robotsTxt, sitemapXml, structuredData } from "./seo.ts";

/** The repository, named once: every link to it on the page comes from here. */
export const repositoryUrl = "https://github.com/adrianeyre/review-loop";

/** The website's own address, which `CNAME` gives GitHub Pages. */
export const siteDomain = "review-loop.adrianeyre.co.uk";

/** AI Office, which the skill needs: its website and its repository. */
export const aiOfficeUrl = "https://ai-office.adrianeyre.co.uk";
export const aiOfficeRepositoryUrl = "https://github.com/adrianeyre/ai-office";

const root = join(import.meta.dirname, "..");
const source = import.meta.dirname;
const output = join(source, "dist");

const siteUrl = `https://${siteDomain}`;
const { version } = JSON.parse(
  readFileSync(join(root, "package.json"), "utf8"),
) as {
  version: string;
};

/**
 * CHANGELOG.md, which semantic-release writes on each release, as HTML for
 * the footer's Version dialog: its title dropped and its headings moved
 * under the dialog's (release `##` → `h3`, section `###` → `h4`).
 */
function changelogHtml(): string {
  const file = join(root, "CHANGELOG.md");
  if (!existsSync(file)) {
    return "<p>No releases yet: the first one will be 1.0.0.</p>";
  }
  const markdown = readFileSync(file, "utf8")
    .replace(/^# .*\n/, "")
    .replaceAll(/^(#{2,5}) /gm, "#$1 ");
  return marked.parse(markdown, { async: false, gfm: true });
}

/** Each `{{NAME}}` placeholder in the page, and what it becomes. */
const placeholders: Record<string, string> = {
  REPO_URL: repositoryUrl,
  REPO_NAME: repositoryUrl.split("/").at(-1) ?? "review-loop",
  SITE_URL: siteUrl,
  AI_OFFICE_URL: aiOfficeUrl,
  AI_OFFICE_REPO_URL: aiOfficeRepositoryUrl,
  SKILL_URL: `${repositoryUrl}/tree/main/.claude/skills/review-loop`,
  VERSION: version,
  CHANGELOG_HTML: changelogHtml(),
  STRUCTURED_DATA: structuredData({
    siteUrl,
    repositoryUrl,
    version,
    aiOfficeUrl,
  }),
};

/**
 * The static files (`site/public/`) plus `CNAME` and the files for
 * crawlers, gathered in a folder of their own that Vite serves and copies
 * into `dist/` as they are.
 */
function gatherPublicFiles(): string {
  const folder = mkdtempSync(join(tmpdir(), "review-loop-site-"));
  cpSync(join(source, "public"), folder, { recursive: true });
  writeFileSync(join(folder, "CNAME"), `${siteDomain}\n`);
  const today = new Date().toISOString().slice(0, 10);
  writeFileSync(join(folder, "sitemap.xml"), sitemapXml(siteUrl, today));
  writeFileSync(join(folder, "robots.txt"), robotsTxt(siteUrl));
  writeFileSync(
    join(folder, "llms.txt"),
    llmsTxt(siteUrl, repositoryUrl, aiOfficeUrl),
  );
  return folder;
}

function config(publicDir: string): InlineConfig {
  return {
    configFile: false,
    root: source,
    // Relative, so the built page works from any folder as well as the
    // domain's root.
    base: "./",
    publicDir,
    logLevel: "warn",
    plugins: [
      react(),
      {
        name: "review-loop-placeholders",
        transformIndexHtml: (page) =>
          page.replaceAll(/\{\{([A-Z_]+)\}\}/g, (match, name: string) => {
            const value = placeholders[name];
            if (value === undefined) {
              throw new Error(
                `site/index.html names an unknown placeholder ${match}`,
              );
            }
            return value;
          }),
      },
    ],
    resolve: { dedupe: ["react", "react-dom"] },
    build: {
      outDir: output,
      emptyOutDir: true,
      target: "es2022",
    },
  };
}

const mode = process.argv[2];
const publicDir = gatherPublicFiles();

if (mode === "--dev") {
  const server = await createServer(config(publicDir));
  await server.listen();
  server.printUrls();
} else if (mode === "--preview") {
  const server = await preview(config(publicDir));
  server.printUrls();
} else {
  try {
    await build(config(publicDir));
  } finally {
    rmSync(publicDir, { recursive: true, force: true });
  }
  console.log(`Built the website in ${output}`);
}
