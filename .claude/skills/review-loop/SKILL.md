---
name: review-loop
description: 'AI review loop for GitHub PRs: one PR, every open PR in a repo, or every open PR across an org. A reviewer model (ChatGPT by default, or any AI provider AI Office serves) reviews for correctness, security, performance and good coding practice, and posts the verdict on GitHub; while it requests changes, a coder model (Claude by default, or any AI provider) fixes what is right, replies to every finding and pushes, and the reviewer re-reviews, until it approves or a round limit (default 10) hands the PR to a human. Needs AI Office (https://ai-office.adrianeyre.co.uk). Use when the user asks to review-loop, review and fix, or have an AI review a PR URL (https://github.com/OWNER/REPO/pull/123), a PR list (https://github.com/OWNER/REPO/pulls) or an org (https://github.com/ORG). `/review-loop help` shows every option.'
---

A **reviewer** model reviews pull requests and a **coder** model fixes them, round after round, until the reviewer approves or the round limit is reached. At that point a human takes over. Invoking this skill is the user's authorisation to post reviews, push fix commits to PR branches, reply on review threads and label PRs, so don't stop to confirm each one. `--dry-run` is the exception.

Every model call goes through the **AI Office** gateway (<https://ai-office.adrianeyre.co.uk>), which routes each request to one of the user's AI Accounts by the model's name. The one exception is the default coder: Claude, which runs as a sub-agent of this Claude Code session.

`SKILL_DIR` is this skill's base directory. `REVIEW` is `python3 SKILL_DIR/scripts/review.py` and `FIX` is `python3 SKILL_DIR/scripts/fix.py`.

## 0. Help

If the arguments are `help`, `--help`, `-h` or `?`, or the user asks what the skill can do, output the contents of [HELP.md](HELP.md) verbatim as your reply and stop. Do nothing else.

If the arguments are `setup`, run `REVIEW setup` and stop. It adds the default settings that are missing to the `env` block of `~/.claude/settings.json` and changes nothing else. Report what it added, where the backup is, and where the Gateway Key comes from. If `gateway_key` starts with `MISSING`, tell the user to add `AI_OFFICE_GATEWAY_KEY` to that `env` block themselves; never write a key yourself.

If the arguments are `config`, followed by options or not, or the user asks to see or change the saved settings without naming a PR ("set the coder model to sonnet", "make the coder effort xhigh", "use Gemini as the reviewer from now on", "show my review-loop settings"), run `REVIEW config` with the matching options and stop:

- No options: show the saved and effective settings as a short table.
- With options (`--reviewer`, `--reviewer-model`, `--reviewer-effort`, `--coder`, `--coder-model`, `--coder-effort`, `--max-rounds`, `--parallel`, `--url`, `--outdated`, `--include-dependabot true|false`; pass `default` to clear one back to its default): it writes them to `~/.claude/settings.json`. Report each change (`from` → `to`) and its `notes`.

A setting changed this way applies from the next run, in this session too. Options given with a PR target apply to that run only and are never saved.

## 1. Settings

Each setting comes from the arguments first: a flag, or the same thing said in plain English ("review with Gemini", "let Grok fix it", "use gpt-6.1-terra", "fix with sonnet", "at most 5 rounds"). Next come the saved settings, in this order:

1. The `env` block of `~/.claude/settings.json`, which the scripts read fresh on every run. That's where `setup` and `config` save them.
2. The environment.
3. `~/.config/review-loop/env`.

Last come the defaults. If `AI_OFFICE_URL` and `AI_OFFICE_GATEWAY_KEY` aren't set but Claude Code itself runs through AI Office (`ANTHROPIC_BASE_URL` plus an `aio_gk_…` `ANTHROPIC_AUTH_TOKEN`), the scripts use those. A flag naming a provider outranks a saved model from a different provider.

| Setting           | Flag                | Env                           | Default                                  |
| ----------------- | ------------------- | ----------------------------- | ---------------------------------------- |
| Reviewer provider | `--reviewer`        | `REVIEW_LOOP_REVIEWER`        | `chatgpt`                                |
| Reviewer model    | `--reviewer-model`  | `REVIEW_LOOP_REVIEWER_MODEL`  | the provider's default (below)           |
| Reviewer effort   | `--reviewer-effort` | `REVIEW_LOOP_REVIEWER_EFFORT` | `high`                                   |
| Coder provider    | `--coder`           | `REVIEW_LOOP_CODER`           | `claude`                                 |
| Coder model       | `--coder-model`     | `REVIEW_LOOP_CODER_MODEL`     | Claude: this session's model; others: the provider's default |
| Coder effort      | `--coder-effort`    | `REVIEW_LOOP_CODER_EFFORT`    | `high` (Claude: this session's effort)   |
| Max rounds        | `--max-rounds`      | `REVIEW_LOOP_MAX_ROUNDS`      | `10`                                     |
| Parallel PRs      | `--parallel`        | `REVIEW_LOOP_PARALLEL`        | `5`                                      |
| Outdated check    | `--outdated`        | `REVIEW_LOOP_OUTDATED`        | `changed` (or `all`, `off`)              |
| Dependabot PRs    | `--include-dependabot` | `REVIEW_LOOP_INCLUDE_DEPENDABOT` | `false` (skip them)                |
| Work dir          | (none)              | `REVIEW_LOOP_WORKDIR`         | `$TMPDIR/review-loop`                    |

**Providers:** `chatgpt`, `claude`, `grok`, `gemini`, `deepseek`, `zai`, `minimax`, `kimi`, `qwen`, `openrouter` and `ollama`. The aliases `openai`, `anthropic`, `xai`, `google` and `glm` also work. A model alone is enough, since its name gives the provider (`gemini-…` is Gemini). Default models: ChatGPT `gpt-6.2-sol`, Claude `claude-opus-5-5`. For any other provider, the first model of that provider that AI Office lists.

Older flags still work: `--chatgpt-model` means `--reviewer-model`, and `--claude-model` means `--coder-model`.

**Claude as the coder** (the default) is an Agent-tool sub-agent. Map the coder model to the Agent's `model`: `opus`, `sonnet`, `haiku` or `fable`, or a full ID (`claude-sonnet-5-5` → `sonnet`). If unset, omit `model`. Pass `effort` only when `--coder-effort` or its env var is set.

Other flags: `--review-only` (one review round, no fixing), `--dry-run` (review, but post and push nothing; implies `--review-only`), `--rereview`, `--include-drafts`, `--include-dependabot`, `--limit N`, `--author LOGIN`, `--review-requested`.

Check the environment's settings with `printenv | grep -E '^(REVIEW_LOOP_|AI_OFFICE_URL)'`. Never print `AI_OFFICE_GATEWAY_KEY` or `REVIEWER_GH_TOKEN`.

## 2. Preflight

Run `REVIEW preflight` with whichever of `--reviewer`, `--reviewer-model`, `--reviewer-effort`, `--coder`, `--coder-model`, `--coder-effort` and `--max-rounds` the arguments set.

It checks the Gateway Key, that AI Office answers at `AI_OFFICE_URL`, the providers and models, and that each needed agent tool (Codex or Claude Code) is installed. It prints the resolved reviewer and coder, any warnings, and the models AI Office offers per provider.

If it fails, show the user its error and stop. The error says how to fix it. If AI Office isn't set up at all, point the user to <https://ai-office.adrianeyre.co.uk>. Show any warnings, then carry on.

If `settings_missing` isn't empty, this is the first run since the skill was installed, or a new default has been added since. Run `REVIEW setup` and tell the user in one line which defaults were saved to `~/.claude/settings.json`, and that they can edit them there. Skip this with `--dry-run`.

Tell the user the settings in one line, e.g. `ChatGPT gpt-6.2-sol (high) reviews · Claude (this session) codes · max 10 rounds · via https://ai-office.home`.

## 3. Parse the target

| Input                                                                  | Meaning                                                                              |
| ---------------------------------------------------------------------- | ------------------------------------------------------------------------------------ |
| `https://HOST/OWNER/REPO/pull/N` or `OWNER/REPO#N`                     | single PR                                                                            |
| `https://HOST/OWNER/REPO/pulls` (any query string) or `OWNER/REPO`     | all open PRs in the repo                                                             |
| `https://HOST/ORG`, `https://HOST/orgs/ORG/...`, or `ORG` with `--org` | all open PRs across every repo in the org (or user account)                          |
| `N` alone                                                              | single PR in the repo of the current directory (`gh repo view --json nameWithOwner`) |

`HOST` is `github.com` unless the URL says otherwise. For any other host, prefix every `gh` command with `GH_HOST=HOST`, and pass `--host HOST` to every `REVIEW` and `FIX` command. If `gh auth status --hostname HOST` shows no login, say so and stop. If no target is given, ask for one.

## 4. Build the PR queue

**Single PR:** `gh pr view N -R OWNER/REPO --json number,title,state,isDraft,headRefOid,author`. If it's closed or merged, say so and stop.

**Repo:** `gh pr list -R OWNER/REPO --state open --limit 200 --json number,title,isDraft,headRefOid,author`.

**Org:** `gh search prs --owner ORG --state open --limit 200 --json repository,number,title,isDraft,author`. Search caps out at 1000 results; if the org has more open PRs than `--limit`, say how many were left out.

Apply `--author`, `--review-requested` (`--search "review-requested:@me"`) and `--limit`. Drop drafts unless `--include-drafts`. Drop PRs by Dependabot (author login `dependabot[bot]`, which `gh` shows as `app/dependabot`) unless `--include-dependabot` is passed, `REVIEW_LOOP_INCLUDE_DEPENDABOT` is `true`, or `--author` names Dependabot.

Then run `REVIEW status --repo OWNER/REPO --pr N` for each PR. It reads the loop's markers off the PR and returns `state` and `next_round`:

- `approved`: the loop already approved it. **Skip** unless `--rereview` (a fresh loop starts at round 1).
- `handed_off`: already given to a human. **Skip** unless `--rereview`.
- `in_progress`: an earlier run stopped mid-loop. **Resume** at `next_round`. If that's past max rounds, hand it off (step 7) without reviewing.
- `none`: start at round 1.

Whatever the state, if `github_approved` is true, GitHub already shows the PR as approved (by a person, another tool or the loop). **Skip** it unless `--rereview`. For a single PR target, say it's already approved and that `--rereview` reviews it anyway, then stop.

Unless `--review-only` is set, look for PRs with `head_repo` ≠ the repo and `maintainer_can_modify` false. Nobody can push to those, so they get `--review-only` treatment. Say so.

Tell the user the queue in one line and carry on, e.g. `Looping 6 PRs: #88, #87 (resuming at round 3), …; skipped 2 drafts, 3 by Dependabot, 1 approved, 1 approved on GitHub, 1 with a human`. For an org, prefix each with its repo.

## 5. Gather repo context once per repo

Collect each repo's documented standards once, so the reviewer and the coder both judge by the repo's own rules. For an org queue, do this for every repo that has a PR in the queue. Write each digest to `WORKDIR/digests/OWNER__REPO.md`.

From the default branch, read whichever exist: `CLAUDE.md`, `AGENTS.md`, `CONTRIBUTING.md`, `CODING_STANDARDS.md`, `README.md` (skim), `.github/pull_request_template.md`, and any standards file under `docs/`. Use `gh api repos/OWNER/REPO/contents/PATH --jq .content | base64 -d`. Condense to a ≤300-word **standards digest**. Note the stack too: language, test framework, linter, and exactly what CI runs (from `.github/workflows/*`), because the coder runs the same checks.

If several PRs share an obvious pattern (a batch of similar generated changes, one dependency bumped across many packages), read one or two existing examples of it on the default branch and add "what a correct one looks like" to the digest.

**Don't overstate conventions.** The reviewer blocks on whatever the digest calls a rule, and every wrongful block costs a whole fix round, so every rule must be earned:

- **Tag every rule `[BLOCKING]` or `[NIT]`.** Only these can be `[BLOCKING]`:
  - a rule written down in the repo's docs;
  - a check CI actually runs (read `.github/workflows/*` and the build config; don't infer it from a config file existing);
  - a convention that most comparable code on the default branch follows (see the next point).

  Everything else is `[NIT]`.
- **Measure before calling something a convention.** Count how many comparable files on the default branch use the pattern (a sparse clone plus `grep -l … | wc -l` is enough) and write the count into the digest, e.g. "`validateInput()` called: 10/707 handlers → [NIT]". Below roughly 80% adoption it's a nit.
- **Lint limits in a config file aren't automatically enforced.** If CI doesn't run the linter, count existing violations on the default branch. If many files already break the limit, it's `[NIT]`.
- **A reference example shows a good PR; it isn't a spec.** Only what the reference does *and* what most of the codebase does can be `[BLOCKING]`.
- **Lead the digest with:** "Only `[BLOCKING]` rules, or concrete bugs, breakage or security issues, justify REQUEST_CHANGES."

Past failure: a digest written from one reference file presented its habits as rules. They were used by 1%, 22% and 61% of comparable files, and 7 PRs were wrongly blocked.

## 6. The loop

Work through the queue in waves of up to `--parallel` PRs. Each PR in a wave runs its own loop. Within a wave, do the same step for every PR at once: all reviews together, then all fixes together. Let `WD` be `WORKDIR/OWNER__REPO__N`.

### 6a. Review

For each PR, run in the background (`run_in_background: true`; a high-effort review of a big PR can take many minutes):

```bash
REVIEW review --repo OWNER/REPO --pr N --host HOST --digest WORKDIR/digests/OWNER__REPO.md \
  [--reviewer P] [--reviewer-model M] [--reviewer-effort E] [--coder P] [--max-rounds N] [--outdated MODE] [--dry-run] \
  > WD.review.json 2> WD.review.log
```

Wait for its completion notification; don't poll. The last line of the `.json` file is the result:

- `verdict`: `APPROVED`, `CHANGES_REQUESTED`, `COMMENTED` or `FAILED`. The exit code is 0, 2, 3 or 1 to match.
- `round`, `reviewer`, `model`, `must_fix`, `still_open`, `nits`, `resolved`, `url` and `headline`.
- `outdated`: how many npm packages and GitHub Actions aren't on their latest version, and `outdated_comment` (`posted`, `updated` or `none`). The script posts these as one PR comment, updated each round. It is **information only**: never let it change the verdict, never ask the coder to bump versions because of it, and never hand off because of it.

With `--dry-run`, the would-be review is in the `.log`.

The script decides the verdict itself (any must-fix, or an earlier must-fix still open, means `CHANGES_REQUESTED`). It posts the review and resolves the threads the reviewer says are addressed. Don't second-guess the verdict and don't post anything of your own.

If `downgraded_to_comment` is true, GitHub refused the verdict because you authored the PR. The loop still follows the reviewer's verdict. Mention once that `REVIEWER_GH_TOKEN` fixes this.

### 6b. Decide

| Result                                     | Next                                                                                                  |
| ------------------------------------------ | ----------------------------------------------------------------------------------------------------- |
| `APPROVED`                                 | Done ✅                                                                                                |
| `--review-only` / `--dry-run`, any verdict | Done                                                                                                  |
| `CHANGES_REQUESTED`, round < max           | Fix (6c)                                                                                              |
| `CHANGES_REQUESTED`, round = max           | Hand off (7): `reached the limit of <max> review rounds without approval`                             |
| `COMMENTED` (couldn't review)              | Hand off (7): `the reviewer could not fully review this PR: <headline>`                                |
| `FAILED`                                   | Stop this PR and record the error. Don't hand off; it's a tooling problem. If AI Office is down, every PR will fail, so stop the run and tell the user. |

### 6c. Fix

**Coder is Claude (the default).** For every PR that needs a fix, launch one `general-purpose` sub-agent, all in one message, with `model` (and `effort`) from the coder settings. Each prompt is the full contents of [coder-brief.md](coder-brief.md) followed by:

```
REPO: OWNER/REPO   HOST: HOST   PR: N — <title>   ROUND: <round> of <max>
WORKDIR: WD
STANDARDS DIGEST:
<the repo's digest>

You are this Claude Code session's sub-agent, so you run the mechanics yourself:
1. Run: FIX prepare --repo OWNER/REPO --pr N --workdir WD --host HOST
   It prints one JSON line. If `result` is BLOCKED, return that line and stop.
2. Read `findings_file`, then work in WD as the brief says.
3. Write your answer (the brief's JSON) to `replies_file`.
4. Run: FIX finish --repo OWNER/REPO --pr N --workdir WD --host HOST --round <round> --coder claude [--coder-model M]
   If it says COMMIT_FAILED, fix what the hooks report, update replies_file, and run finish again (at most twice).
5. Return finish's JSON line, exactly as printed.
```

**Coder is any other provider.** For each PR, run in the background:

```bash
FIX run --repo OWNER/REPO --pr N --workdir WD --host HOST --round <round> --digest WORKDIR/digests/OWNER__REPO.md \
  [--coder P] [--coder-model M] [--coder-effort E] > WD.fix.json 2> WD.fix.log
```

It checks out the branch, runs the model as an agent tool through AI Office in WD (edits and shell confined to WD), then commits, pushes and replies.

Either way, the result is one JSON line with a `result`:

- `PUSHED`: go back to 6a for the next round.
- `NO_CHANGES`: the coder declined everything, with reasons. Go back to 6a so the reviewer can weigh the replies. If this happens **twice in a row** on the same PR, the two models are deadlocked: hand off (7) with `the reviewer and the coder disagree: <headline>`.
- `BLOCKED` (or `COMMIT_FAILED` that stuck): hand off (7) with `the coder could not apply fixes: <reason>`.

After each round, tell the user in one line per PR, e.g. `#88 round 3/10: ChatGPT 2 must-fix → Claude pushed a1b2c3d (fixed 2, declined 1)`.

## 7. Hand off to a human

```bash
REVIEW handoff --repo OWNER/REPO --pr N --host HOST --reason "<reason>"
```

This adds the `needs-human-review` label (creating it if needed) and posts a `🙋 Human review needed` comment with an end marker, so later runs skip the PR until `--rereview`.

## 8. Report

A compact table, one row per PR (with the repo for an org queue):

| PR  | Result                 | Rounds | Fixes pushed | Last verdict / headline               |
| --- | ---------------------- | ------ | ------------ | ------------------------------------- |
| #88 | ✅ Approved            | 3      | 2            | —                                     |
| #87 | 🙋 Human review needed | 10     | 9            | race in cache invalidation still open |
| #85 | ⚠️ Failed              | 1      | 0            | AI Office 503: no Grok account        |

Then one line of totals (approved / handed to a human / failed / skipped), and list every PR that needs a human, with its link.

## Rules

- **The reviewer reviews and the coder fixes. Never swap the roles.** Don't review the code yourself, overrule the verdict, resolve review threads or approve anything. The scripts own the verdict and resolving threads.
- **The loop stops at max rounds, without exception.** Hand off rather than squeezing in one more round.
- Never merge, close, or force-push a PR, never push to a default branch, and never dismiss a review.
- Every reviewer call, and every coder that isn't Claude, goes through AI Office (`REVIEW` and `FIX run`). Never call a provider some other way to work around an AI Office failure; report the failure instead.
- Keep the Gateway Key and the reviewer token out of anything you print, post or commit.
