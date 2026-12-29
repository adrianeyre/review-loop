// The files search engines and AI crawlers read alongside the website:
// `sitemap.xml`, `robots.txt` and `llms.txt`, and the page's structured
// data. site/build.ts writes them into `site/dist/`.

/** The page's one-line pitch, shared by `llms.txt` and the structured data. */
export const tagline =
  "A Claude Code skill where an AI reviewer reviews your GitHub pull requests and an AI coder fixes them, round after round through the AI Office gateway, until the reviewer approves or a human takes over. ChatGPT reviews and Claude codes by default; either role can be any provider AI Office serves.";

const escapeXml = (text: string) =>
  text
    .replaceAll("&", "&amp;")
    .replaceAll("<", "&lt;")
    .replaceAll(">", "&gt;")
    .replaceAll('"', "&quot;")
    .replaceAll("'", "&apos;");

/** The sitemap: the one page, its share image and when it was last built (`YYYY-MM-DD`). */
export function sitemapXml(siteUrl: string, lastModified: string): string {
  return [
    '<?xml version="1.0" encoding="UTF-8"?>\n',
    '<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9" xmlns:image="http://www.google.com/schemas/sitemap-image/1.1">\n',
    "  <url>\n",
    `    <loc>${escapeXml(`${siteUrl}/`)}</loc>\n`,
    `    <lastmod>${lastModified}</lastmod>\n`,
    "    <image:image>\n",
    `      <image:loc>${escapeXml(`${siteUrl}/og-image.png`)}</image:loc>\n`,
    "    </image:image>\n",
    "  </url>\n",
    "</urlset>\n",
  ].join("");
}

/** Every crawler may read everything, and is told where the sitemap is. */
export function robotsTxt(siteUrl: string): string {
  return `User-agent: *\nAllow: /\n\nSitemap: ${siteUrl}/sitemap.xml\n`;
}

/** A plain-text summary for language models (llmstxt.org). */
export function llmsTxt(
  siteUrl: string,
  repositoryUrl: string,
  aiOfficeUrl: string,
): string {
  return `# review-loop

> ${tagline}

It needs AI Office (${aiOfficeUrl}) set up, with an AI Account for each provider used and an Owner-tool Gateway Key: every model call goes through AI Office's AI Gateway. Claude runs through Claude Code; every other provider through the Codex CLI.

The reviewer covers correctness, security and vulnerabilities, breakage, tests, the repository's own standards, performance, good coding practice and dependency bumps. Performance and good coding practice findings are always nits and never block approval.

Settings live in the \`env\` block of \`~/.claude/settings.json\` (\`REVIEW_LOOP_REVIEWER\`, \`REVIEW_LOOP_REVIEWER_MODEL\`, \`REVIEW_LOOP_REVIEWER_EFFORT\`, \`REVIEW_LOOP_CODER\`, \`REVIEW_LOOP_CODER_MODEL\`, \`REVIEW_LOOP_CODER_EFFORT\`, \`REVIEW_LOOP_MAX_ROUNDS\`, \`REVIEW_LOOP_PARALLEL\`, \`AI_OFFICE_URL\`, \`AI_OFFICE_GATEWAY_KEY\`); \`/review-loop setup\` saves the defaults and \`/review-loop config\` changes them.

## Links

- [Website](${siteUrl}/)
- [Source and README](${repositoryUrl})
- [The skill's instructions](${repositoryUrl}/blob/main/.claude/skills/review-loop/SKILL.md)
- [Changelog](${repositoryUrl}/blob/main/CHANGELOG.md)
- [Every option and setting](${repositoryUrl}/blob/main/.claude/skills/review-loop/HELP.md)
- [AI Office](${aiOfficeUrl})
`;
}

/**
 * schema.org data for the page, as one graph: the website, the page, the
 * skill as a developer application, its source code and its author. Google
 * reads it for rich results and AI search engines for what the page is.
 */
export function structuredData({
  siteUrl,
  repositoryUrl,
  version,
  aiOfficeUrl,
}: {
  siteUrl: string;
  repositoryUrl: string;
  version: string;
  aiOfficeUrl: string;
}): string {
  const home = `${siteUrl}/`;
  const author = {
    "@type": "Person",
    "@id": `${home}#author`,
    name: "Adrian Eyre",
    url: "https://github.com/adrianeyre",
  };
  const data = {
    "@context": "https://schema.org",
    "@graph": [
      {
        "@type": "WebSite",
        "@id": `${home}#website`,
        url: home,
        name: "review-loop",
        description: tagline,
        inLanguage: "en-GB",
        publisher: { "@id": `${home}#author` },
      },
      {
        "@type": "WebPage",
        "@id": `${home}#webpage`,
        url: home,
        name: "review-loop: AI code review that fixes your pull requests",
        description: tagline,
        inLanguage: "en-GB",
        isPartOf: { "@id": `${home}#website` },
        about: { "@id": `${home}#app` },
        primaryImageOfPage: {
          "@type": "ImageObject",
          url: `${siteUrl}/og-image.png`,
          width: 1200,
          height: 630,
        },
        dateModified: new Date().toISOString().slice(0, 10),
      },
      {
        "@type": "SoftwareApplication",
        "@id": `${home}#app`,
        name: "review-loop",
        alternateName: "/review-loop",
        description: tagline,
        url: home,
        image: `${siteUrl}/og-image.png`,
        screenshot: `${siteUrl}/og-image.png`,
        applicationCategory: "DeveloperApplication",
        applicationSubCategory: "AI code review",
        operatingSystem: "macOS, Linux, Windows",
        softwareVersion: version,
        softwareRequirements: `Claude Code, the Codex CLI, the GitHub CLI and AI Office (${aiOfficeUrl})`,
        releaseNotes: `${repositoryUrl}/blob/main/CHANGELOG.md`,
        downloadUrl: repositoryUrl,
        installUrl: `${home}#install`,
        keywords:
          "AI code review, pull requests, GitHub, Claude Code, ChatGPT, Claude, review loop",
        author: { "@id": `${home}#author` },
        offers: { "@type": "Offer", price: "0", priceCurrency: "GBP" },
      },
      {
        "@type": "SoftwareSourceCode",
        "@id": `${home}#source`,
        name: "review-loop",
        codeRepository: repositoryUrl,
        programmingLanguage: ["Python", "Markdown"],
        runtimePlatform: "Claude Code",
        version,
        targetProduct: { "@id": `${home}#app` },
        author: { "@id": `${home}#author` },
      },
      author,
    ],
  };
  // Safe inside <script>: no "</" can close the element early.
  return JSON.stringify(data, null, 2).replaceAll("</", "<\\/");
}
