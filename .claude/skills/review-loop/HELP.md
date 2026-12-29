# /review-loop

An AI **reviewer** reviews a pull request. While it requests changes, an AI **coder** reads its findings, fixes what's right, answers every finding and pushes. Then the reviewer reviews again. The loop ends when the **reviewer approves**, or after **10 rounds** (configurable). At that point the PR is labelled `needs-human-review` and handed to a person. PRs GitHub already shows as approved, by anyone, are skipped unless you pass `--rereview`, and PRs by `dependabot[bot]` unless you pass `--include-dependabot`.

By default **ChatGPT reviews** and **Claude codes**. Either role can be any AI provider AI Office serves.

## You need AI Office

Every model call goes through the AI Gateway in **AI Office** (<https://ai-office.adrianeyre.co.uk>). The gateway routes each request to one of your AI Accounts by the model's name. The one exception is the default coder: Claude, which runs inside this Claude Code session. Set up AI Office first:

1. Run AI Office (see <https://ai-office.adrianeyre.co.uk> for the quick start).
2. Add an **AI Account** for each provider you'll use (for the defaults, a ChatGPT subscription or OpenAI API key), in AI Settings → AI Accounts.
3. Make an Owner-tool **Gateway Key** (AI Settings → Gateway Keys). If Claude Code already runs through AI Office (`ANTHROPIC_BASE_URL` and an `aio_gk_…` `ANTHROPIC_AUTH_TOKEN` in `~/.claude/settings.json`), you're done: the skill uses those. Otherwise set `AI_OFFICE_GATEWAY_KEY` (see Settings).
4. Run `/review-loop setup` once, or just use the skill, since the first run does it for you. It saves the default settings to `~/.claude/settings.json` for you to edit.

You also need the **Codex CLI** (`codex`) for every provider except Claude, **Claude Code** (`claude`) for a Claude reviewer, and the **GitHub CLI** (`gh`) logged in.

## Usage

```
/review-loop <target> [options]
/review-loop setup      save the default settings to ~/.claude/settings.json (missing ones only)
/review-loop config     show your saved settings, or change them (below)
/review-loop help       this page
```

| Target                                                       | What gets reviewed                     |
| ------------------------------------------------------------ | -------------------------------------- |
| `https://github.com/OWNER/REPO/pull/123` or `OWNER/REPO#123` | one PR                                 |
| `https://github.com/OWNER/REPO/pulls` or `OWNER/REPO`        | every open PR in the repo              |
| `https://github.com/ORG` or `ORG --org`                      | every open PR in every repo of the org |
| `123`                                                        | PR 123 in the current directory's repo |

GitHub Enterprise URLs work too (`https://HOST/...`); `gh` must be logged in to that host.

## Options

| Option                  | Default                     | What it does                                                                                             |
| ----------------------- | --------------------------- | -------------------------------------------------------------------------------------------------------- |
| `--reviewer PROVIDER`   | `chatgpt`                   | Who reviews. Any provider in the table below.                                                            |
| `--reviewer-model M`    | the provider's default      | The reviewing model, e.g. `gpt-6.1-terra`, `claude-sonnet-5-5`, `gemini-…`. A model alone also picks its provider. |
| `--reviewer-effort L`   | `high`                      | The reviewer's reasoning effort: `low`, `medium`, `high` or `xhigh` (Claude also takes `max`; the others `minimal`).           |
| `--coder PROVIDER`      | `claude`                    | Who fixes. Any provider in the table below.                                                              |
| `--coder-model M`       | Claude: this session's model | The fixing model. For Claude: `opus`, `sonnet`, `haiku`, `fable` or a full ID.                          |
| `--coder-effort L`      | `high` (Claude: this session's) | The coder's reasoning effort.                                                                         |
| `--max-rounds N`        | `10`                        | Reviews per PR before a human takes over. A round is one review plus, if changes are requested, one fix.  |
| `--review-only`         | off                         | One review per PR and no fixing.                                                                         |
| `--dry-run`             | off                         | Review, but post, push and label nothing; shows what would be posted. Implies `--review-only`.          |
| `--rereview`            | off                         | Start a fresh loop on PRs that are already approved (by the loop or on GitHub) or handed to a human.     |
| `--include-drafts`      | off                         | Include draft PRs.                                                                                       |
| `--include-dependabot`  | off                         | Include PRs by `dependabot[bot]`, which are skipped by default.                                          |
| `--author LOGIN`        | all                         | Only PRs by this author.                                                                                 |
| `--review-requested`    | off                         | Only PRs that request your review.                                                                       |
| `--limit N`             | `200`                       | At most N PRs in the queue.                                                                              |
| `--parallel N`          | `5`                         | PRs worked on at once.                                                                                   |
| `--outdated MODE`       | `changed`                   | Check npm packages and GitHub Actions for newer versions: `changed` (files the PR touches), `all` or `off`. Reported in a comment; never blocks approval. |

`--chatgpt-model` and `--claude-model` still work, as `--reviewer-model` and `--coder-model`.

Plain English works too: *"review-loop OWNER/REPO#12, Gemini reviews, Claude Sonnet fixes, max 5 rounds"*.

## AI providers

| Provider     | Name to use  | Models          | Default model       | Reached with                          |
| ------------ | ------------ | --------------- | ------------------- | ------------------------------------- |
| ChatGPT      | `chatgpt`    | `gpt-*`, `o*`, `codex-*` | `gpt-6.2-sol` | Codex                              |
| Claude       | `claude`     | `claude-*`      | `claude-opus-5-5`   | Claude Code as reviewer; this session as coder |
| Grok         | `grok`       | `grok-*`        | first AI Office lists | Codex                               |
| Gemini       | `gemini`     | `gemini-*`, `gemma-*` | first listed  | Codex                                 |
| DeepSeek     | `deepseek`   | `deepseek-*`    | first listed        | Codex                                 |
| Z.ai         | `zai`        | `glm-*`         | first listed        | Codex                                 |
| MiniMax      | `minimax`    | `MiniMax-*`     | first listed        | Codex                                 |
| Kimi         | `kimi`       | `kimi-*`, `moonshot-*` | first listed | Codex                                 |
| Qwen         | `qwen`       | `qwen*`, `qwq-*` | first listed       | Codex                                 |
| OpenRouter   | `openrouter` | `vendor/model`  | first listed        | Codex                                 |
| Ollama       | `ollama`     | `model:tag`     | first listed        | Codex                                 |

Aliases: `openai`, `anthropic`, `xai`, `google`, `glm`. Run `/review-loop` with any target and it prints the models AI Office offers per provider before it starts.

A different model reviewing from the one fixing is what makes the loop worth having. You'll get a warning if both are the same provider.

## Settings

Save your settings in the **`env` block of `~/.claude/settings.json`**, where Claude Code keeps its own. Claude Code passes that block to every command it runs. `/review-loop setup` (or the first run) adds the defaults below that aren't there yet, and never changes one you've set:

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

The first two lines are Claude Code's own, and only there if Claude Code runs through AI Office. When they point at AI Office with a Gateway Key, the skill uses them, so you don't need `AI_OFFICE_GATEWAY_KEY` at all.

To make Gemini review and Claude Sonnet fix, in at most 6 rounds, change three values and add one:

```json
"REVIEW_LOOP_REVIEWER": "gemini",
"REVIEW_LOOP_REVIEWER_MODEL": "",
"REVIEW_LOOP_CODER_MODEL": "sonnet",
"REVIEW_LOOP_MAX_ROUNDS": "6"
```

### The coder's model and effort

`REVIEW_LOOP_CODER_MODEL` and `REVIEW_LOOP_CODER_EFFORT` are saved empty, which means:

- **Claude coding (the default)**: the fix runs as a sub-agent of this Claude Code session, so an empty model and effort mean *this session's*. Set the model to `opus`, `sonnet`, `haiku` or `fable`, or a full ID such as `claude-sonnet-5-5`. Set the effort to `low`, `medium`, `high`, `xhigh` or `max`.
- **Any other coder**: an empty model means the provider's default (see AI providers), and an empty effort means `high`. Set the model to any model AI Office lists for that provider, and the effort to `minimal`, `low`, `medium`, `high` or `xhigh`.

A model on its own also picks its provider: `REVIEW_LOOP_CODER_MODEL=gemini-3-pro` makes Gemini the coder. A bigger model and a higher effort fix more on each round but cost more and take longer. A smaller one (`sonnet`, `haiku`) suits lots of small PRs.

```json
"REVIEW_LOOP_CODER_MODEL": "sonnet",
"REVIEW_LOOP_CODER_EFFORT": "xhigh"
```

The same change from Claude Code: `/review-loop config --coder-model sonnet --coder-effort xhigh`. For one run only: `/review-loop OWNER/REPO#12 --coder-model haiku --coder-effort low`. To go back to the defaults: `/review-loop config --coder-model default --coder-effort default`.

### Changing your settings

Run `/review-loop config` with what to change, or just ask in plain English. Changes are saved to `~/.claude/settings.json` and apply from the next run:

```
/review-loop config --coder-model sonnet --coder-effort xhigh     # Claude Sonnet fixes, thinking harder
/review-loop config --coder grok                                  # Grok fixes (Grok's default model)
/review-loop config --coder-model gemini-3-pro                    # a model picks its provider: Gemini fixes
/review-loop config --reviewer claude --reviewer-model claude-opus-5-5
/review-loop config --reviewer-effort xhigh --max-rounds 6
/review-loop config --outdated all                                 # check every package.json and workflow, not just the PR's
/review-loop config --include-dependabot true                     # review Dependabot's PRs too
/review-loop config --coder-model default --coder-effort default  # back to this session's model and effort
/review-loop config                                               # show what's saved
```

"Set the coder model to sonnet and its effort to xhigh" does the same. Changing a provider clears a saved model that isn't that provider's. Efforts are `low`, `medium`, `high` and `xhigh`, plus `max` for Claude and `minimal` for the others. As coder, Claude also takes the aliases `opus`, `sonnet`, `haiku` and `fable`. Options given with a PR (`/review-loop OWNER/REPO#12 --coder-model haiku`) apply to that run only.

An empty value means "the default". Settings are looked up in this order, and the first one found wins:

1. Options on the command (`--reviewer gemini`).
2. The `env` block of `~/.claude/settings.json`, read fresh on every run, so a change applies at once.
3. The environment (`export REVIEW_LOOP_…`).
4. `~/.config/review-loop/env` (`KEY=VALUE` lines; `REVIEW_LOOP_ENV_FILE` names another file).
5. The defaults.

A provider given as an option outranks a saved model from another provider: with `gpt-6.2-sol` saved, `--reviewer gemini` uses Gemini's default model. Keep keys out of anything you commit.

| Variable                      | Default                    | Meaning                                                                                       |
| ----------------------------- | -------------------------- | --------------------------------------------------------------------------------------------- |
| `AI_OFFICE_GATEWAY_KEY`       | Claude Code's `ANTHROPIC_AUTH_TOKEN` if it's a Gateway Key | An Owner-tool Gateway Key (`aio_gk_…`) from AI Office → AI Settings → Gateway Keys. |
| `AI_OFFICE_URL`               | Claude Code's `ANTHROPIC_BASE_URL` if it's AI Office, else `https://ai-office.home` | The AI Office address (without `/v1`), e.g. `http://localhost:3045` for a local `pnpm dev`. |
| `REVIEW_LOOP_REVIEWER`        | `chatgpt`                  | Default for `--reviewer`.                                                                     |
| `REVIEW_LOOP_REVIEWER_MODEL`  | the provider's default     | Default for `--reviewer-model`.                                                               |
| `REVIEW_LOOP_REVIEWER_EFFORT` | `high`                     | Default for `--reviewer-effort`.                                                              |
| `REVIEW_LOOP_CODER`           | `claude`                   | Default for `--coder`.                                                                        |
| `REVIEW_LOOP_CODER_MODEL`     | Claude: this session's     | Default for `--coder-model`.                                                                  |
| `REVIEW_LOOP_CODER_EFFORT`    | `high` (Claude: this session's) | Default for `--coder-effort`.                                                            |
| `REVIEW_LOOP_MAX_ROUNDS`      | `10`                       | Default for `--max-rounds`.                                                                   |
| `REVIEW_LOOP_PARALLEL`        | `5`                        | Default for `--parallel`.                                                                     |
| `REVIEW_LOOP_OUTDATED`        | `changed`                  | Default for `--outdated`: `changed`, `all` or `off`.                                          |
| `REVIEW_LOOP_INCLUDE_DEPENDABOT` | `false`                 | `true` reviews PRs by `dependabot[bot]` too, as `--include-dependabot` does.                  |
| `REVIEW_LOOP_NPM_REGISTRY`    | `https://registry.npmjs.org` | The npm registry the version check asks.                                                    |
| `REVIEW_LOOP_WORKDIR`         | `$TMPDIR/review-loop`      | Where PR branches are cloned to fix them (one folder per PR, reused between rounds).          |
| `REVIEW_LOOP_ENV_FILE`        | `~/.config/review-loop/env` | The settings file.                                                                           |
| `REVIEWER_GH_TOKEN`           | *(unset: your `gh` login)* | Post reviews as a different GitHub account. GitHub doesn't let you approve your own PRs, so without this, verdicts on your own PRs post as comments. The loop still follows the verdict. |
| `CODEX_BIN`                   | `codex`                    | Path to the Codex CLI.                                                                        |
| `CLAUDE_BIN`                  | `claude`                   | Path to Claude Code (for a Claude reviewer).                                                  |
| `GH_HOST`                     | `github.com`               | GitHub host when the target isn't a URL.                                                      |

## What the reviewer checks

Every round, the reviewer works through these areas, most important first:

| Area | What it looks for | Can it block approval? |
| --- | --- | --- |
| Correctness | Whether the change does what the PR says; logic errors, edge cases, unhandled errors and race conditions. | Yes |
| Security and vulnerabilities | Injection, missing authorisation, committed secrets, vulnerable packages and more, on every PR. | Yes, when exploitable, or for a committed secret |
| Breakage | Existing callers, types, config and data contracts, and CI checks the change makes fail. | Yes |
| Tests | New behaviour or fixes without tests, where the repository tests comparable code; security fixes without a test. | Yes, when a required test is missing |
| The repository's own standards | Breaches of the standards digest: the rules in `CLAUDE.md`, `AGENTS.md`, `CONTRIBUTING.md` and CI. | Only rules tagged blocking |
| Performance | Repeated queries, slow algorithms, blocking work, growing memory and missing caching. | Never |
| Good coding practice | Unclear names, duplication, dead code, swallowed errors, bypassed types and tangled structure. | Never |
| Dependency bumps | Breaking changes that affect how the repository uses the package, and known vulnerabilities. | Yes, when a bump breaks something or adds an exploitable vulnerability |

Each finding is one of two kinds:

- **`must-fix`** blocks approval. While one is open, the verdict is changes requested.
- **`nit`**, short for nitpick, doesn't. It's a small improvement to take or leave.

What the reviewer reads: the PR's title, description and diff, the changed files in full where they fit, CI results, the standards digest (a short summary of your repo's own rules) and earlier review threads with the coder's replies.

What it doesn't do: it doesn't run the code, and it doesn't replace dedicated scanning or a human review of sensitive changes.

The separate `📦 Dependency versions` comment ([below](#outdated-packages-and-actions)) comes from the script, not the reviewer, and never affects the verdict.

### Security and vulnerability review

Every PR gets a security pass, whatever it says it's about. The reviewer follows untrusted input from where it enters to where it's used, and checks for:

- **Secrets**: keys, tokens and passwords committed or logged.
- **Injection**: SQL or NoSQL, shell commands, `eval`, templates, headers, logs, and model output that gets trusted or run.
- **Cross-site scripting** and unsafe URLs.
- **Authentication and authorisation** gaps: missing checks, insecure direct object references, unverified JWTs.
- **Request forgery**: CSRF, server-side request forgery and open redirects.
- **Files and paths**: path traversal, zip slip, unsafe uploads.
- **Unsafe parsing**: deserialisation, XXE and ReDoS.
- **Weak cryptography**, and TLS verification turned off.
- **Data exposure**: personal data or stack traces in logs and responses, permissive CORS.
- **Infrastructure and CI**: wildcard IAM, public buckets, root containers, and risky GitHub Actions (`pull_request_target`, untrusted `${{ github.event.* }}` in `run:`, unpinned actions, broad `permissions`).
- **Dependencies and supply chain**: known CVEs in added or bumped packages, typo-squats, install scripts, unpinned sources.
- **Resource limits** and **race conditions**.

Security findings are titled `Security: …`. Each names the weakness, with its CWE number where known, and the concrete attack. Any exploitable vulnerability or committed secret is **must-fix**, so the PR can't be approved until it's fixed. Theoretical issues the code can't reach aren't raised. Every review's summary ends with a security line: what was checked and what was found.

The coder fixes security findings at the root and adds a test that proves the attack no longer works. For a committed secret, it removes the secret and tells you to **rotate** it, since it stays in the Git history.

The review is a strong extra pair of eyes, not a replacement for a dedicated scanner or a human security review on sensitive changes. Pair it with your CI's dependency and secret scanning.

### Performance and good coding practice

The reviewer also looks for:

- **Performance**: a query or API call per item in a loop, missing pagination, slow algorithms on data that grows, async calls that could run together, blocking work, memory that's never released, repeated work, heavy front-end changes and missing caching in CI.
- **Good coding practice**: unclear names, duplication, dead code, swallowed errors, bypassed types and tangled structure.

These findings are titled `Performance: …` or `Best practice: …`. **They never block approval**: the script always posts them as `[nit]`, whatever the model says. When the reviewer requests changes for another reason, the coder also fixes the cheap, safe ones and replies to the rest. A real bug or breakage is still raised as one, and can be must-fix.

### Outdated packages and actions

After each review, the loop checks dependency versions itself:

- **npm**: every package in `dependencies`, `devDependencies`, `peerDependencies` and `optionalDependencies`, against the npm registry's latest version.
- **GitHub Actions**: every `uses: owner/repo@ref` in workflows and `action.yml`, against the action's latest release. A SHA-pinned action is compared by the version in its comment (`@3d3c42e… # v7.0.1`). A major-only ref like `@v4` counts as current until there's a `v5`.

Anything behind goes into **one PR comment**, `📦 Dependency versions`. It's a table of package, file, current version, latest version and how far behind (major, minor or patch), and it's updated in place each round rather than posted again. **It's information only.** It never changes the verdict, never blocks an approval, and the coder doesn't act on it. If nothing is out of date, no comment is posted.

By default only the `package.json` and workflow files the PR adds or changes are checked. Set `REVIEW_LOOP_OUTDATED` (or `--outdated`) to `all` to check the whole repository, or `off` to turn it off. Lookups that fail, such as for private packages, are skipped and counted.

## What you'll see on the PR

- **The reviewer's review each round**: `🤖 ChatGPT review: round N of 10`, with inline `[must-fix]` or `[nit]` findings (titled `Security: …`, `Performance: …` or `Best practice: …` where they apply), a security line and a performance line in the summary, and the verdict.
- **The coder's reply on every finding** (`🛠️ Claude: Fixed in abc1234: …` or `🛠️ Claude: Not changed: …`) and its fix commits.
- **Threads resolved by the reviewer** once it agrees they're addressed. The coder never resolves them.
- **A `📦 Dependency versions` comment** when npm packages or GitHub Actions aren't on their latest version, updated each round. It never blocks approval.
- **On approval**: an `APPROVE` review, and the loop stops.
- **On reaching the limit, or a deadlock**: the `needs-human-review` label and a `🙋 Human review needed` comment.

The loop's state lives in hidden markers on the PR, so an interrupted run carries on at the right round. The skill never merges, closes, force-pushes or dismisses a review; merging is always left to you.
