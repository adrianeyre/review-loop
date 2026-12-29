# Review Loop

[![Release](https://github.com/adrianeyre/review-loop/actions/workflows/release.yml/badge.svg?branch=main)](https://github.com/adrianeyre/review-loop/actions/workflows/release.yml)
[![Latest release](https://img.shields.io/github/v/release/adrianeyre/review-loop?sort=semver)](https://github.com/adrianeyre/review-loop/releases/latest)
[![Node](https://img.shields.io/badge/node-%3E%3D26-339933?logo=node.js&logoColor=white)](package.json)
[![pnpm](https://img.shields.io/badge/pnpm-%3E%3D12-F69220?logo=pnpm&logoColor=white)](package.json)
[![Conventional Commits](https://img.shields.io/badge/Conventional%20Commits-1.0.0-FE5196?logo=conventionalcommits&logoColor=white)](https://www.conventionalcommits.org)
[![semantic-release](https://img.shields.io/badge/semantic--release-conventionalcommits-e10079?logo=semantic-release)](https://github.com/semantic-release/semantic-release)

**One AI reviews your pull request. Another fixes it. Round again, until it's approved.**

`/review-loop` is a [Claude Code](https://claude.com/claude-code) skill. An AI **reviewer** reviews a GitHub pull request, every open PR in a repo, or every open PR in an org. While it requests changes, an AI **coder** reads the findings, fixes what's right, replies to every finding and pushes. Then the reviewer reviews again. The loop stops when the reviewer **approves**, or after **10 rounds** (configurable). At that point the PR is labelled `needs-human-review` for a person to take over.

Every review covers **correctness, security and vulnerabilities**, breakage, tests and your repo's own standards. It also comments on **performance and good coding practice**, without ever blocking on them. By default **ChatGPT reviews** and **Claude codes**. Either role can be any AI provider [AI Office](https://ai-office.adrianeyre.co.uk) serves: ChatGPT, Claude, Grok, Gemini, DeepSeek, Z.ai, MiniMax, Kimi, Qwen, OpenRouter or Ollama.

Website: <https://review-loop.adrianeyre.co.uk> · Terms: [GLOSSARY.md](GLOSSARY.md) · For AI agents: [AGENTS.md](AGENTS.md)

---

## Contents

- [You need AI Office](#you-need-ai-office)
- [Requirements](#requirements)
- [Install](#install)
- [Usage](#usage)
- [Options](#options)
- [AI providers](#ai-providers)
- [Settings](#settings)
- [How it works](#how-it-works)
- [What it reviews](#what-it-reviews)
- [Security and vulnerability review](#security-and-vulnerability-review)
- [Performance and good coding practice](#performance-and-good-coding-practice)
- [Outdated packages and actions](#outdated-packages-and-actions)
- [What you'll see on the PR](#what-youll-see-on-the-pr)
- [Repository layout](#repository-layout)
- [The website](#the-website)
- [Checks](#checks)
- [Releases](#releases)

---

## You need AI Office

> [!IMPORTANT]
> **You need [AI Office](https://ai-office.adrianeyre.co.uk) set up to use this skill.** Every model call goes through its AI Gateway, which routes each request to one of your AI Accounts by the model's name.

1. Set up and run AI Office: follow the quick start at <https://ai-office.adrianeyre.co.uk>. The skill expects it at **`https://ai-office.home`** unless you set `AI_OFFICE_URL`.
2. Add an **AI Account** for each provider you'll use, in AI Settings → AI Accounts. For the defaults that's a ChatGPT subscription or an OpenAI API key. Claude, the default coder, runs in your own Claude Code session.
3. Make an Owner-tool **Gateway Key** (`aio_gk_…`) in AI Settings → Gateway Keys.
   - If Claude Code already runs through AI Office, you're done. That means `~/.claude/settings.json` sets `ANTHROPIC_BASE_URL` to AI Office and `ANTHROPIC_AUTH_TOKEN` to a Gateway Key, and the skill reuses both.
   - Otherwise set `AI_OFFICE_GATEWAY_KEY` (see [Settings](#settings)).

## Requirements

- **AI Office**, as above.
- **[Claude Code](https://claude.com/claude-code)**, which runs the skill and is the default coder. It also runs a Claude reviewer.
- **The [Codex CLI](https://developers.openai.com/codex/cli)** (`codex`). It's the client for every provider except Claude.
- **The [GitHub CLI](https://cli.github.com)** (`gh`), logged in (`gh auth login`) as an account that can review and push to your repos.
- **Python 3** and **Git**, which the skill's scripts use.

## Install

The skill is one folder, [`.claude/skills/review-loop/`](.claude/skills/review-loop). Copy it into your Claude Code skills. Nothing else in this repository comes with it, and that includes the website.

```bash
git clone https://github.com/adrianeyre/review-loop.git
mkdir -p ~/.claude/skills
cp -R review-loop/.claude/skills/review-loop ~/.claude/skills/
```

Then, in Claude Code:

```text
/review-loop setup     # save the default settings to ~/.claude/settings.json
/review-loop config    # check them
/review-loop help      # every option and setting
```

`setup` adds the default settings to the `env` block of `~/.claude/settings.json`. It adds only those not there yet, never changes one you've set, and keeps a backup (`settings.json.review-loop.bak`). If you skip it, the first run does it for you.

To use the skill in one project only, copy the folder to that project's `.claude/skills/` instead.

## Usage

```text
/review-loop <target> [options]
/review-loop setup      save the default settings (missing ones only)
/review-loop config     show your saved settings, or change them
/review-loop help       every option and setting
```

| Target                                                       | What gets reviewed                     |
| ------------------------------------------------------------ | -------------------------------------- |
| `https://github.com/OWNER/REPO/pull/123` or `OWNER/REPO#123` | one PR                                 |
| `https://github.com/OWNER/REPO/pulls` or `OWNER/REPO`        | every open PR in the repo              |
| `https://github.com/ORG` or `ORG --org`                      | every open PR in every repo of the org |
| `123`                                                        | PR 123 in the current directory's repo |

GitHub Enterprise URLs work too (`https://HOST/...`) when `gh` is logged in to that host.

Examples:

```text
/review-loop https://github.com/OWNER/REPO/pull/42
/review-loop OWNER/REPO --author octocat --max-rounds 5
/review-loop OWNER/REPO#42 --reviewer gemini --coder-model sonnet --coder-effort xhigh
/review-loop ORG --org --review-only --dry-run
```

Plain English works too: _"review-loop OWNER/REPO#12, Gemini reviews, Claude Sonnet fixes, max 5 rounds"_.

## Options

Options apply to one run. To change the defaults, see [Settings](#settings).

| Option                 | Default                         | What it does                                                                                                |
| ---------------------- | ------------------------------- | ----------------------------------------------------------------------------------------------------------- |
| `--reviewer PROVIDER`  | `chatgpt`                       | Who reviews: any provider below.                                                                            |
| `--reviewer-model M`   | the provider's default          | The reviewing model. A model alone also picks its provider.                                                 |
| `--reviewer-effort L`  | `high`                          | The reviewer's reasoning effort: `low`, `medium`, `high`, `xhigh` (Claude also `max`; others `minimal`).    |
| `--coder PROVIDER`     | `claude`                        | Who fixes: any provider below.                                                                              |
| `--coder-model M`      | Claude: this session's model    | The fixing model. Claude takes `opus`, `sonnet`, `haiku`, `fable` or a full ID.                             |
| `--coder-effort L`     | `high` (Claude: this session's) | The coder's reasoning effort.                                                                               |
| `--max-rounds N`       | `10`                            | Reviews per PR before a human takes over. A round is one review plus, if needed, one fix.                   |
| `--review-only`        | off                             | One review per PR and no fixing.                                                                            |
| `--dry-run`            | off                             | Review, but post, push and label nothing. Shows what would be posted. Implies `--review-only`.              |
| `--rereview`           | off                             | Start a fresh loop on PRs already approved (by the loop or on GitHub) or handed to a human.                 |
| `--include-drafts`     | off                             | Include draft PRs.                                                                                          |
| `--include-dependabot` | off                             | Include PRs by `dependabot[bot]`, which are skipped by default.                                             |
| `--author LOGIN`       | all                             | Only PRs by this author.                                                                                    |
| `--review-requested`   | off                             | Only PRs that request your review.                                                                          |
| `--limit N`            | `200`                           | At most N PRs in the queue.                                                                                 |
| `--parallel N`         | `5`                             | PRs worked on at once.                                                                                      |
| `--outdated MODE`      | `changed`                       | Check npm packages and GitHub Actions for newer versions: `changed`, `all` or `off`. Never blocks approval. |

## AI providers

| Provider   | Name to use  | Models                   | Default model                               | Reached with                                 |
| ---------- | ------------ | ------------------------ | ------------------------------------------- | -------------------------------------------- |
| ChatGPT    | `chatgpt`    | `gpt-*`, `o*`, `codex-*` | `gpt-6.2-sol`                               | Codex                                        |
| Claude     | `claude`     | `claude-*`               | `claude-opus-5-5`; as coder, this session's | Claude Code (reviewer); this session (coder) |
| Grok       | `grok`       | `grok-*`                 | the first AI Office lists                   | Codex                                        |
| Gemini     | `gemini`     | `gemini-*`, `gemma-*`    | the first listed                            | Codex                                        |
| DeepSeek   | `deepseek`   | `deepseek-*`             | the first listed                            | Codex                                        |
| Z.ai       | `zai`        | `glm-*`                  | the first listed                            | Codex                                        |
| MiniMax    | `minimax`    | `MiniMax-*`              | the first listed                            | Codex                                        |
| Kimi       | `kimi`       | `kimi-*`, `moonshot-*`   | the first listed                            | Codex                                        |
| Qwen       | `qwen`       | `qwen*`, `qwq-*`         | the first listed                            | Codex                                        |
| OpenRouter | `openrouter` | `vendor/model`           | the first listed                            | Codex                                        |
| Ollama     | `ollama`     | `model:tag`              | the first listed                            | Codex                                        |

Aliases: `openai`, `anthropic`, `xai`, `google`, `glm`. Before it starts, every run prints the models AI Office offers for each provider.

Having a different model review than the one that fixes is what makes the loop worth having. You'll get a warning if both roles use the same provider.

## Settings

### Where they live

Settings live in the **`env` block of `~/.claude/settings.json`**, beside Claude Code's own. This is what `/review-loop setup` saves:

```json
{
  "env": {
    "ANTHROPIC_BASE_URL": "https://ai-office.home",
    "ANTHROPIC_AUTH_TOKEN": "aio_gk_…",
    "AI_OFFICE_URL": "https://ai-office.home",
    "REVIEW_LOOP_REVIEWER": "chatgpt",
    "REVIEW_LOOP_REVIEWER_MODEL": "gpt-6.2-sol",
    "REVIEW_LOOP_REVIEWER_EFFORT": "high",
    "REVIEW_LOOP_CODER": "claude",
    "REVIEW_LOOP_CODER_MODEL": "",
    "REVIEW_LOOP_CODER_EFFORT": "",
    "REVIEW_LOOP_MAX_ROUNDS": "10",
    "REVIEW_LOOP_PARALLEL": "5",
    "REVIEW_LOOP_OUTDATED": "changed",
    "REVIEW_LOOP_INCLUDE_DEPENDABOT": "false"
  }
}
```

The first two lines are Claude Code's own, and they're only there if Claude Code runs through AI Office. When they point at AI Office with a Gateway Key, the skill uses them. Then you need neither `AI_OFFICE_GATEWAY_KEY` nor, usually, `AI_OFFICE_URL`.

### Changing them

Run `/review-loop config` with what to change, or ask in plain English ("set the coder model to sonnet and its effort to xhigh"). Changes are saved to `~/.claude/settings.json` and apply from the next run.

```text
/review-loop config --coder-model sonnet --coder-effort xhigh     # Claude Sonnet fixes, thinking harder
/review-loop config --coder grok                                  # Grok fixes, with its default model
/review-loop config --coder-model gemini-3-pro                    # a model picks its provider: Gemini fixes
/review-loop config --reviewer claude --reviewer-model claude-opus-5-5
/review-loop config --reviewer-effort xhigh --max-rounds 6
/review-loop config --url http://localhost:3045                   # AI Office elsewhere
/review-loop config --outdated all                                # check every package.json and workflow
/review-loop config --include-dependabot true                    # review Dependabot's PRs too
/review-loop config --coder-model default --coder-effort default  # back to the defaults
/review-loop config                                               # show what's saved
```

You can also edit the file. For example, to make Gemini review and Claude Sonnet fix, in at most 6 rounds:

```json
"REVIEW_LOOP_REVIEWER": "gemini",
"REVIEW_LOOP_REVIEWER_MODEL": "",
"REVIEW_LOOP_CODER_MODEL": "sonnet",
"REVIEW_LOOP_MAX_ROUNDS": "6"
```

If you change a provider, a saved model that belongs to a different provider is cleared.

### The coder's model and effort

`REVIEW_LOOP_CODER_MODEL` and `REVIEW_LOOP_CODER_EFFORT` are saved empty, which means the default:

- **When Claude codes (the default)**, the fix runs as a sub-agent of your Claude Code session, so empty means _this session's_ model and effort.
  - Model: `opus`, `sonnet`, `haiku`, `fable` or a full ID such as `claude-sonnet-5-5`.
  - Effort: `low`, `medium`, `high`, `xhigh` or `max`.
- **When another provider codes**, empty means its default model and `high` effort.
  - Model: any model AI Office lists for that provider.
  - Effort: `minimal`, `low`, `medium`, `high` or `xhigh`.
- **A model on its own picks its provider.** `"REVIEW_LOOP_CODER_MODEL": "gemini-3-pro"` makes Gemini the coder.

```json
"REVIEW_LOOP_CODER_MODEL": "sonnet",
"REVIEW_LOOP_CODER_EFFORT": "xhigh"
```

A bigger model and a higher effort fix more on each round, but cost more and take longer. `sonnet` or `haiku` suit lots of small PRs. To change them for one run only, use `/review-loop OWNER/REPO#12 --coder-model haiku --coder-effort low`.

The reviewer works the same way with `REVIEW_LOOP_REVIEWER_MODEL` and `REVIEW_LOOP_REVIEWER_EFFORT`. A Claude reviewer runs through Claude Code via AI Office, so it needs a full model ID rather than an alias.

### Every variable

| Variable                         | Default                                                                             | Meaning                                                                                                                                                                              |
| -------------------------------- | ----------------------------------------------------------------------------------- | ------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------ |
| `AI_OFFICE_GATEWAY_KEY`          | Claude Code's `ANTHROPIC_AUTH_TOKEN`, if it's a Gateway Key                         | An Owner-tool Gateway Key (`aio_gk_…`) from AI Office → AI Settings → Gateway Keys.                                                                                                  |
| `AI_OFFICE_URL`                  | Claude Code's `ANTHROPIC_BASE_URL` if it's AI Office, else `https://ai-office.home` | AI Office's address, without `/v1` (e.g. `http://localhost:3045` for a local `pnpm dev`).                                                                                            |
| `REVIEW_LOOP_REVIEWER`           | `chatgpt`                                                                           | Who reviews.                                                                                                                                                                         |
| `REVIEW_LOOP_REVIEWER_MODEL`     | the provider's default                                                              | The reviewing model.                                                                                                                                                                 |
| `REVIEW_LOOP_REVIEWER_EFFORT`    | `high`                                                                              | The reviewer's effort.                                                                                                                                                               |
| `REVIEW_LOOP_CODER`              | `claude`                                                                            | Who fixes.                                                                                                                                                                           |
| `REVIEW_LOOP_CODER_MODEL`        | Claude: this session's; others: the provider's default                              | The fixing model.                                                                                                                                                                    |
| `REVIEW_LOOP_CODER_EFFORT`       | `high` (Claude: this session's)                                                     | The coder's effort.                                                                                                                                                                  |
| `REVIEW_LOOP_MAX_ROUNDS`         | `10`                                                                                | Reviews per PR before a human takes over.                                                                                                                                            |
| `REVIEW_LOOP_PARALLEL`           | `5`                                                                                 | PRs worked on at once.                                                                                                                                                               |
| `REVIEW_LOOP_OUTDATED`           | `changed`                                                                           | Which files the version check reads: `changed` (the PR's), `all` or `off`.                                                                                                           |
| `REVIEW_LOOP_INCLUDE_DEPENDABOT` | `false`                                                                             | `true` reviews PRs by `dependabot[bot]` too, as `--include-dependabot` does.                                                                                                         |
| `REVIEW_LOOP_NPM_REGISTRY`       | `https://registry.npmjs.org`                                                        | The npm registry the version check asks.                                                                                                                                             |
| `REVIEW_LOOP_WORKDIR`            | `$TMPDIR/review-loop`                                                               | Where PR branches are cloned to fix them (one folder per PR, reused between rounds).                                                                                                 |
| `REVIEW_LOOP_ENV_FILE`           | `~/.config/review-loop/env`                                                         | An optional settings file of `KEY=VALUE` lines.                                                                                                                                      |
| `REVIEWER_GH_TOKEN`              | your `gh` login                                                                     | Post reviews as another GitHub account. GitHub won't let you approve your own PRs, so without it the verdict on your own PRs posts as a comment. The loop still follows the verdict. |
| `CODEX_BIN`                      | `codex`                                                                             | Path to the Codex CLI.                                                                                                                                                               |
| `CLAUDE_BIN`                     | `claude`                                                                            | Path to Claude Code, for a Claude reviewer.                                                                                                                                          |
| `GH_HOST`                        | `github.com`                                                                        | The GitHub host when the target isn't a URL.                                                                                                                                         |

An empty value means the default. Settings are looked up in this order, and the first one found wins:

1. Options on the command (`--reviewer gemini`).
2. The `env` block of `~/.claude/settings.json`, read fresh on every run, so a change applies at once.
3. The environment (`export REVIEW_LOOP_…`).
4. `~/.config/review-loop/env` (or the file `REVIEW_LOOP_ENV_FILE` names).
5. The defaults.

A provider given as an option outranks a saved model from another provider. With `gpt-6.2-sol` saved, `--reviewer gemini` uses Gemini's default model. Keep keys out of anything you commit.

## How it works

1. **Queue.** The skill lists the target's open PRs. It skips ones the loop has already approved, ones GitHub already shows as approved by anyone, and ones handed to a human, unless you pass `--rereview`. It also skips drafts and PRs by `dependabot[bot]`, unless you pass `--include-drafts` or `--include-dependabot`.
2. **Standards.** It reads the repo's own standards (`CLAUDE.md`, `AGENTS.md`, `CONTRIBUTING.md`, CI workflows) into a short digest of blocking and nit rules.
3. **Review.** The reviewer gets:
   - the diff (lockfiles and deleted files stubbed, and capped at 180k characters);
   - the changed files, CI results and the standards digest;
   - every earlier thread, with the coder's replies.

   It answers in a strict JSON schema: a verdict, `must-fix` and `nit` findings, and the status of each earlier thread.

4. **Verdict.** The script, not the model, decides the verdict: any must-fix finding means changes requested. It then posts a GitHub review with inline comments. Findings that don't land on the diff go into the review's body. Threads the reviewer agrees are addressed get resolved.
5. **Fix.** The coder checks out the branch in its own working folder and fixes what's right. It runs the repo's checks, replies to every finding ("Fixed in abc1234: …" or "Not changed: …"), and pushes a normal commit. It never force-pushes and never resolves threads.
6. **Repeat** until the reviewer approves or the round limit is reached. If two rounds in a row change nothing, the PR is treated as deadlocked and handed off.
7. **Hand-off.** A PR that hits the round limit or deadlocks gets the `needs-human-review` label and a comment saying why.

The loop's state lives in hidden markers on the PR, so an interrupted run carries on at the right round. **The skill never merges, closes, force-pushes or dismisses a review.** Merging is always left to you.

## What it reviews

Every round, the reviewer works through these areas, most important first:

| Area                                                               | What it looks for                                                                                                | Can it block approval?                                                 |
| ------------------------------------------------------------------ | ---------------------------------------------------------------------------------------------------------------- | ---------------------------------------------------------------------- |
| Correctness                                                        | Whether the change does what the PR says; logic errors, edge cases, unhandled errors and race conditions.        | Yes                                                                    |
| [Security and vulnerabilities](#security-and-vulnerability-review) | Injection, missing authorisation, committed secrets, vulnerable packages and more, on every PR.                  | Yes, when exploitable, or for a committed secret                       |
| Breakage                                                           | Existing callers, types, config and data contracts, and CI checks the change makes fail.                         | Yes                                                                    |
| Tests                                                              | New behaviour or fixes without tests, where the repository tests comparable code; security fixes without a test. | Yes, when a required test is missing                                   |
| The repository's own standards                                     | Breaches of the standards digest: the rules in `CLAUDE.md`, `AGENTS.md`, `CONTRIBUTING.md` and CI.               | Only rules tagged blocking                                             |
| [Performance](#performance-and-good-coding-practice)               | Repeated queries, slow algorithms, blocking work, growing memory and missing caching.                            | Never                                                                  |
| [Good coding practice](#performance-and-good-coding-practice)      | Unclear names, duplication, dead code, swallowed errors, bypassed types and tangled structure.                   | Never                                                                  |
| Dependency bumps                                                   | Breaking changes that affect how the repository uses the package, and known vulnerabilities.                     | Yes, when a bump breaks something or adds an exploitable vulnerability |

Each finding is one of two kinds:

- **`must-fix`** blocks approval. While one is open, the verdict is changes requested.
- **`nit`**, short for nitpick, doesn't. It's a small improvement to take or leave.

What the reviewer reads: the PR's title, description and diff, the changed files in full where they fit, CI results, the standards digest (a short summary of your repo's own rules) and earlier review threads with the coder's replies.

What it doesn't do: it doesn't run the code, and it doesn't replace dedicated scanning or a human review of sensitive changes.

The separate `📦 Dependency versions` comment ([below](#outdated-packages-and-actions)) comes from the script, not the reviewer, and never affects the verdict.

## Security and vulnerability review

Every PR gets a security pass, whatever it says it's about. The reviewer reads the diff as an attacker would. It follows untrusted input (requests, headers, uploads, webhooks, environment, CLI arguments, queue messages, model output) from where it enters to where it's used, and checks:

| Area                             | What it looks for                                                                                                                                                               |
| -------------------------------- | ------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| Secrets                          | Keys, tokens, passwords and private keys committed in code, config, fixtures or logs; `.env` files added.                                                                       |
| Injection                        | SQL/NoSQL built from strings, shell commands with input, `eval`, template, header, log and prompt injection.                                                                    |
| Cross-site scripting             | Unescaped HTML (`innerHTML`, `dangerouslySetInnerHTML`, `v-html`), `javascript:` URLs, weakened CSP.                                                                            |
| Authentication and authorisation | Missing auth on new routes or jobs, client-only checks, insecure direct object references, unverified JWTs.                                                                     |
| Request forgery                  | CSRF, server-side request forgery (including cloud metadata), open redirects.                                                                                                   |
| Files and paths                  | Path traversal, zip slip, unrestricted uploads, insecure temporary files.                                                                                                       |
| Parsing                          | Unsafe deserialisation (`pickle`, `yaml.load`), XXE, ReDoS.                                                                                                                     |
| Cryptography                     | MD5/SHA-1 for passwords, hard-coded keys, weak randomness, TLS verification turned off.                                                                                         |
| Data exposure                    | Personal data, tokens or stack traces in logs and responses; permissive CORS.                                                                                                   |
| Infrastructure and CI            | Wildcard IAM, public buckets, root containers; GitHub Actions with `pull_request_target`, untrusted `${{ github.event.* }}` in `run:`, unpinned actions or broad `permissions`. |
| Dependencies                     | Known CVEs in added or bumped packages, typo-squats, install scripts, unpinned sources, lockfile mismatches.                                                                    |
| Resource limits and races        | Unbounded work driven by input, missing timeouts and rate limits, time-of-check to time-of-use races.                                                                           |

How findings are handled:

- **They're labelled.** Each is titled `Security: …` and names the weakness, with its CWE number where known, and the concrete attack.
- **They block approval.** Any exploitable vulnerability or committed secret is **must-fix**, so the PR isn't approved until it's fixed.
- **Only reachable issues count.** Issues the code can't reach aren't raised.
- **Every summary reports on security.** It ends with a line saying what was checked and what was found.
- **The coder fixes the cause.** It fixes security findings at the root rather than hiding them, and adds a test that proves the attack no longer works.
- **Committed secrets get flagged for rotation.** The coder removes the secret and tells you to **rotate** it, because it stays in the Git history.

The review is a strong extra pair of eyes, not a replacement for dedicated scanning (dependency, secret and code scanning in CI) or a human security review of sensitive changes.

## Performance and good coding practice

The reviewer also comments on how well the change will run and how easy it will be to look after:

| Area                     | What it looks for                                                                                                    |
| ------------------------ | -------------------------------------------------------------------------------------------------------------------- |
| Data access              | A query or API call per item in a loop (N+1), missing pagination, fetching more than is used, queries with no index. |
| Algorithms and waiting   | Nested loops over data that grows, async calls that could run together, blocking work on a request path.             |
| Memory and repeated work | Loading everything where streaming would do, listeners or connections never released, the same result fetched twice. |
| Front end and CI         | Avoidable re-renders, heavy new dependencies, missing caching.                                                       |
| Clarity and structure    | Misleading names, functions doing several jobs, duplication, dead code, logic in the wrong layer.                    |
| Errors and types         | Swallowed errors, bypassed type checks, hidden side effects.                                                         |

How findings are handled:

- **They're labelled.** Each is titled `Performance: …` or `Best practice: …`.
- **They never block approval.** The script always posts them as `[nit]`, whatever severity the model gives, so they can't fail a review.
- **The coder fixes the cheap ones.** When the reviewer requests changes for another reason, the coder also fixes the cheap, safe ones and replies to the rest. If the PR is approved, they stay as comments for you to act on or ignore.
- **Real bugs still count.** A slow query that times out, or a swallowed error that loses data, is raised as a bug and can be must-fix.

## Outdated packages and actions

After each review, the loop checks dependency versions itself. It doesn't leave this to the model.

| What           | Where it looks                                                                                        | Compared with                       |
| -------------- | ----------------------------------------------------------------------------------------------------- | ----------------------------------- |
| npm packages   | `dependencies`, `devDependencies`, `peerDependencies`, `optionalDependencies` in every `package.json` | the npm registry's `latest` version |
| GitHub Actions | every `uses: owner/repo@ref` in `.github/workflows/*.yml` and `action.yml`                            | the action's latest GitHub release  |

How refs are compared:

- **SHA-pinned actions** are compared by the version in their comment (`@3d3c42e… # v7.0.1`).
- **Major-only refs** like `@v4` count as current until a `v5` exists.
- **npm ranges** are compared by the lowest version they name, so `^19.3.0` is behind when `19.3.1` is out.

How it reports:

- **One comment.** Anything behind goes into one PR comment, **`📦 Dependency versions`**. It's a table of package, file, current version, latest version and how far behind (major, minor or patch), and it's edited in place each round rather than posted again.
- **Information only.** It **never changes the verdict or blocks an approval**, and the coder doesn't act on it.
- **Silence when there's nothing to say.** If nothing is out of date, no comment is posted.
- **The reviewer stays out of it.** The reviewer doesn't raise "not the latest version" findings itself. It does still raise a version with a known vulnerability, or a bump that breaks something.

By default only the files the PR adds or changes are checked. Set `REVIEW_LOOP_OUTDATED` (or pass `--outdated`) to `all` to check the whole repository, or to `off` to turn it off. Lookups that fail, such as for private packages, are skipped and counted.

## What you'll see on the PR

- **A review every round**, headed `🤖 ChatGPT review: round N of 10`, with inline `[must-fix]` and `[nit]` findings (titled `Security: …`, `Performance: …` or `Best practice: …` where they apply), a security line and a performance line in the summary, and the verdict.
- **The coder's reply on every finding** (`🛠️ Claude: Fixed in abc1234: …` or `🛠️ Claude: Not changed: …`), and its fix commits.
- **Threads resolved by the reviewer** once it agrees they're addressed.
- **A `📦 Dependency versions` comment** when npm packages or GitHub Actions aren't on their latest version, updated each round. It never blocks approval.
- **On approval**: an `APPROVE` review, and the loop stops.
- **On reaching the limit, or a deadlock**: the `needs-human-review` label and a `🙋 Human review needed` comment.

## Repository layout

```text
.claude/skills/review-loop/      the skill: the only part you install
  SKILL.md                       instructions Claude Code follows
  HELP.md                        what /review-loop help shows
  reviewer-prompt.md             the reviewer's prompt
  coder-brief.md                 the coder's brief
  review-schema.json             the reviewer's answer format
  coder-schema.json              the coder's answer format
  scripts/
    providers.py                 AI Office, providers, models and settings
    review.py                    preflight, setup, config, status, review, hand-off
    fix.py                       check out, commit, push and reply for the coder
    post_review.py               posts reviews to GitHub
    outdated.py                  checks npm packages and GitHub Actions for newer versions
site/                            the website (not part of the skill)
GLOSSARY.md                      the words this repository uses for its concepts
AGENTS.md                        guidance for AI agents working on the repository (CLAUDE.md imports it)
.github/workflows/checks.yml     checks every pull request, and main before a release
.github/workflows/release.yml    check, release, then build and publish the website
```

## The website

The website at <https://review-loop.adrianeyre.co.uk> is one static page in `site/`. It is built with Vite, and its hero demo uses the vendored [Stageshow](https://github.com/benjitaylor/skills) kit. It lives outside the skill's folder, so installing the skill never brings it along.

You need Node 26.15 or later and pnpm 12.29 or later. `devEngines` in `package.json` fetches them if yours are older.

```bash
pnpm install
pnpm site:dev        # serve the page while you edit it
pnpm site:build      # build it into site/dist/
pnpm site:preview    # serve the build
pnpm site:typecheck  # type-check the build, the page script and the demos
pnpm site:a11y       # build it, then check it against WCAG 2.2 AA with axe-core (needs Chrome)
pnpm site:images     # re-render the icons and share image from site/brand/ (needs Chrome)
pnpm check           # Prettier, ESLint, the Python check and the type-check, as CI would
```

`pnpm site:a11y` checks the page in light and dark mode at 320 and 1280 pixels wide, and fails on any WCAG 2.2 AA violation. It isn't part of `pnpm check`, which works without Chrome. It covers only part of WCAG, so check keyboard use, focus and reflow by hand.

## Checks

Every pull request runs [`.github/workflows/checks.yml`](.github/workflows/checks.yml): `pnpm check`, `pnpm site:build` and `pnpm site:a11y`. It has read-only permissions. The release workflow runs the same checks on `main` before it releases anything.

To stop a pull request merging while they fail, make **Check and build** a required status check in the repository's branch rules.

## Releases

Every push to `main` runs [`.github/workflows/release.yml`](.github/workflows/release.yml), which does four things in order. If one fails, the rest don't run:

1. **Check.** It runs the same [checks](#checks) as a pull request, so a broken commit is never released or published.
2. **Release.** [semantic-release](https://semantic-release.gitbook.io) reads the [Conventional Commits](https://www.conventionalcommits.org) since the last tag. `fix:` means a patch, `feat:` a minor version and `feat!:` or `BREAKING CHANGE:` a major one. If they call for a release, it:
   - bumps `version` in `package.json` and writes `CHANGELOG.md`;
   - commits both back to `main` as `chore(release): x.y.z [skip ci]`;
   - tags `vX.Y.Z` and creates a GitHub release.

   The first release is **1.0.0**. The config is in [`.releaserc.json`](.releaserc.json).

3. **Build.** It builds the website from the released commit, so the page shows the current version.
4. **Deploy.** It publishes the site to GitHub Pages.

The release job pushes to `main` with the workflow's `GITHUB_TOKEN`. If `main` is protected, allow GitHub Actions to push to it.
