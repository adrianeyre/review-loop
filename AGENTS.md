# AGENTS.md

Guidance for AI agents (Claude Code, Codex and others) working on this repository. People are welcome to read it too.

## What this is

`/review-loop` is a Claude Code skill. An AI reviewer reviews a GitHub pull request, an AI coder fixes it, and the two take turns until the reviewer approves or the round limit hands the pull request to a human reviewer. Every model call goes through AI Office (https://ai-office.adrianeyre.co.uk). [README.md](README.md) explains it in full.

## Words

Use the terms in [GLOSSARY.md](GLOSSARY.md), and never the words under its _Avoid_ lines, in code comments, docs, prompts and the website. For example, say coder (not fixer), round (not iteration) and finding (not comment). If a new concept needs a name, add it to the glossary in the same change.

## Layout

- `.claude/skills/review-loop/`: **the skill**, the only part anyone installs.
  - `SKILL.md`: the instructions Claude Code follows.
  - `HELP.md`: what `/review-loop help` shows.
  - `reviewer-prompt.md` and `coder-brief.md`: the two roles' instructions.
  - `review-schema.json` and `coder-schema.json`: their answer formats.
  - `scripts/`: the Python behind the skill.
    - `providers.py`: AI Office, providers, models and settings.
    - `review.py`: preflight, setup, config, status, review and hand-off.
    - `fix.py`: the coder's checkout, commit, push and replies.
    - `post_review.py`: posting to GitHub.
    - `outdated.py`: the dependency versions comment.
- `site/`: the website (https://review-loop.adrianeyre.co.uk), built with Vite. It lives outside the skill so installing the skill never brings it along.
  - `site/stageshow/` is the Stageshow kit, vendored as published: don't edit or reformat it.
  - `site/brand/` holds the sources for the icons and share image.
- `.github/workflows/`:
  - `checks.yml`: runs `pnpm check`, `pnpm site:build` and `pnpm site:a11y` on every pull request, with read-only permissions.
  - `release.yml`: on `main`, runs `checks.yml`, then semantic-release, then builds and deploys the website. A failing check stops the release and the deployment.

## Commands

Node 26.15+ and pnpm 12.29+ (`devEngines` fetches them).

```bash
pnpm install
pnpm check            # formatting, lint, Python and types; works without Chrome
pnpm format           # Prettier: write          (pnpm format:check to check)
pnpm lint             # ESLint, strict and type-checked
pnpm lint:python      # byte-compiles the skill's scripts
pnpm site:typecheck   # TypeScript 7 (tsc) over the build, page script and demos
pnpm site:dev         # serve the website while editing
pnpm site:build       # build it into site/dist/
pnpm site:a11y        # build it, then check it against WCAG 2.2 AA with axe-core (needs Chrome)
pnpm site:images      # re-render the icons and share image (needs Chrome)
```

Every script also has `--help`. For example, `python3 .claude/skills/review-loop/scripts/review.py --help`. To try a review without touching GitHub, use `review.py review … --dry-run` or `outdated.py … --dry-run`.

## Rules

- **The skill's Python uses the standard library only.** It runs wherever Claude Code does, with no install step. It shells out to `gh`, `git`, `codex` and `claude`.
- **The script owns the verdict.** It's never the model's free text: any must-fix finding, or an earlier must-fix still open, means changes requested. Performance and best practice findings are always nits, which the script enforces by title. The dependency versions comment never affects it.
- **The loop never merges, closes, force-pushes, dismisses reviews or resolves threads for the coder.** Keep it that way.
- **Secrets stay out of argv and logs.** The Gateway Key reaches Claude Code through a `0600` settings file and Codex through an environment variable. Never print a key, and never write one to `~/.claude/settings.json` on the user's behalf.
- **Settings live in the `env` block of `~/.claude/settings.json`.** A new setting needs all of the following:
  - a `REVIEW_LOOP_*` name;
  - a default in `providers.default_settings()`;
  - validation in `providers.update_settings()`;
  - a flag on `review.py config`;
  - a row in the settings tables in `SKILL.md`, `HELP.md`, `README.md` and `site/index.html`.
- **Docs move together.** A change to options, settings, providers or behaviour updates `HELP.md`, `README.md`, `SKILL.md` and the website in the same change.
- **Name only AI Office among other projects.** Don't mention, link to or copy names from other repositories, projects or companies in code, docs, prompts or the website. The only exceptions are the tools the skill uses (Claude Code, Codex, GitHub, the AI providers) and the website's credited dependencies.
- **Use the latest versions.** That covers Node, npm packages and GitHub Actions. Pin actions to a full commit SHA with the version in a comment (`uses: actions/checkout@<sha> # v7.0.1`).
- **The website meets WCAG 2.2 AA:**
  - 4.5:1 text contrast and 3:1 for controls, in light and dark;
  - full keyboard access, with focus never hidden by the sticky header or footer bar;
  - targets of at least 24px;
  - reflow down to 320px;
  - a pause control for anything that moves;
  - reduced motion respected;
  - the page fully readable without JavaScript.

  `pnpm site:a11y` checks part of this, on every pull request. Check keyboard use, focus and reflow by hand. If you put text on a gradient, add it to `gradientText` in `site/a11y.mts`.

  Keep the Accessibility statement in `site/index.html` true.

- **SEO and sharing.** Keep the page's title under 60 characters and its description under 160. The share image is 1200×630. Re-run `pnpm site:images` after changing anything in `site/brand/`.
- **Formatting.** Prettier formats everything except the skill folder, whose wrapping and tables are deliberate, and the vendored kit. ESLint covers the TypeScript.

## Commits and releases

Use [Conventional Commits](https://www.conventionalcommits.org):

| Prefix                                         | Release |
| ---------------------------------------------- | ------- |
| `fix:`                                         | patch   |
| `feat:`                                        | minor   |
| `feat!:` or a `BREAKING CHANGE:` footer        | major   |
| `docs:`, `chore:`, `refactor:`, `test:`, `ci:` | none    |

semantic-release turns the commits on `main` into the version, `CHANGELOG.md`, a tag and a GitHub release. Never edit `CHANGELOG.md` or the version in `package.json` by hand. Work on a branch and open a pull request: never push to `main`.
