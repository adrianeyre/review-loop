# review-loop

A Claude Code skill in which an AI reviewer reviews a GitHub pull request and an AI coder fixes it, round after round, until the reviewer approves or a human reviewer takes over. These are the words this repository uses for its concepts: use them, and not the words under _Avoid_, in code comments, docs, prompts and the website.

## Roles

**reviewer**:
The AI model that reviews a pull request each round and returns findings and a verdict. ChatGPT by default, but any provider AI Office serves.
_Avoid_: ChatGPT (a provider, not the role), critic, judge

**coder**:
The AI model that fixes what the reviewer found, replies to every finding and pushes. Claude by default, running as a sub-agent of the user's Claude Code session, or any other provider through the Codex CLI.
_Avoid_: fixer, fixer agent, author (the pull request's author is a person)

**human reviewer**:
The person who takes over a pull request after a hand-off. The loop never merges: merging is always a human's call.
_Avoid_: owner, maintainer, admin

## The loop

**target**:
What a run is pointed at: one pull request, every open pull request in a repository, or every open pull request in an organisation.
_Avoid_: scope, input

**queue**:
The pull requests a run will work on, after skipping those already approved, by the loop or on GitHub, and those the loop handed off. Drafts and Dependabot's pull requests are left out too unless a run asks for them.
_Avoid_: backlog, list

**round**:
One review and, when the reviewer requests changes, one fix. Rounds are numbered from 1 per pull request.
_Avoid_: iteration, pass, cycle, loop

**round limit**:
The most rounds a pull request gets before a hand-off: 10 unless set otherwise (`REVIEW_LOOP_MAX_ROUNDS`).
_Avoid_: max loops, cap

**verdict**:
The outcome of a review: changes requested, approved, or could not review. The script, not the model, decides it: any must-fix finding, or an earlier must-fix still open, means changes requested.
_Avoid_: result, decision, outcome

**approval**:
A verdict of approved, posted as a GitHub `APPROVE` review. It ends the loop for that pull request.
_Avoid_: sign-off, pass, LGTM

**hand-off**:
Ending the loop without an approval, at the round limit or on a deadlock: the pull request gets the `needs-human-review` label and a comment saying why. As a verb, two words: the loop hands off a pull request.
_Avoid_: handover, escalation

**deadlock**:
Two rounds in a row in which the coder changed nothing. It ends in a hand-off.
_Avoid_: stalemate, stuck, loop

## Reviews

**review**:
What the reviewer posts on the pull request each round: a GitHub review with a summary, inline findings and the verdict, headed with its round number.
_Avoid_: pass, check, report

**finding**:
One problem the reviewer raises, anchored to a line of the diff where it can be, with what to change and why. Each is must-fix or nit.
_Avoid_: comment, issue, note, remark

**must-fix**:
A finding that blocks approval: a bug, breakage, an exploitable security vulnerability, a committed secret, a missing required test, or a breach of a blocking repository rule.
_Avoid_: blocker, critical, required

**nit**:
A finding that doesn't block approval: performance, good coding practice, style, preference or a small improvement. Short for nitpick.
_Avoid_: minor, suggestion, optional

**security finding**:
A finding about a security weakness or vulnerability, titled `Security: …`, naming the weakness (with its CWE number where known) and the concrete attack. An exploitable one is must-fix.
_Avoid_: vuln, security issue

**performance finding**:
A finding about code that's slower or uses more resources than it needs to, titled `Performance: …`. Always a nit.
_Avoid_: perf issue, optimisation

**best practice finding**:
A finding about good coding practice, such as clarity, duplication, error handling or structure, titled `Best practice: …`. Always a nit.
_Avoid_: code smell, quality issue

**standards digest**:
A short summary of a repository's own rules (from `CLAUDE.md`, `AGENTS.md`, `CONTRIBUTING.md` and its CI), each tagged blocking or nit, that the reviewer judges against and the coder follows.
_Avoid_: rules file, style guide, conventions

**review-loop thread**:
A GitHub review thread the loop started for one finding. The coder replies on it; only the reviewer resolves it, once it agrees the finding is addressed. Threads by people or other tools are context only.
_Avoid_: conversation, comment chain

**marker**:
A hidden HTML comment (`<!-- review-loop:… -->`) on the pull request that records the loop's state, such as each round's verdict and a hand-off, so an interrupted run carries on at the right round.
_Avoid_: tag, flag, metadata

## Fixing

**work dir**:
The folder where the coder checks out a pull request's branch, one per pull request, reused between rounds (`REVIEW_LOOP_WORKDIR`).
_Avoid_: workspace, sandbox, clone

**reply**:
The coder's one-line answer on a finding: fixed, naming the commit, or not changed, with the reason.
_Avoid_: response, comment

**fix commit**:
The ordinary commit the coder pushes each round with its changes. Never a force-push or rewritten history.
_Avoid_: patch, amend

## Reports

**dependency versions comment**:
The one pull request comment, headed `📦 Dependency versions`, listing npm packages and GitHub Actions that aren't on their latest version. It's edited in place each round and never affects the verdict.
_Avoid_: outdated report, version warning, dependency review

## AI Office

**AI Office**:
The self-hosted app (https://ai-office.adrianeyre.co.uk) whose AI Gateway every model call goes through. The skill needs it set up.
_Avoid_: the proxy, the gateway (that's the AI Gateway)

**AI Gateway**:
The part of AI Office that serves model calls at `/v1` and routes each to one of the user's AI Accounts by the model's name.
_Avoid_: proxy, router, load balancer

**AI Account**:
A subscription or API key for one provider, added to AI Office, that the AI Gateway uses to serve calls.
_Avoid_: credentials, login, key

**Gateway Key**:
An Owner-tool key (`aio_gk_…`) from AI Office that lets the skill, Claude Code and the Codex CLI call the AI Gateway.
_Avoid_: API key, token

**provider**:
A company whose models the skill can use in either role, such as ChatGPT, Claude, Grok or Gemini, named in settings by its short name (`chatgpt`, `claude`, `grok`, `gemini`).
_Avoid_: vendor, backend, platform

**model**:
One provider's specific model, such as `gpt-6.2-sol` or `claude-opus-5-5`. A model's name also tells AI Office which provider serves it.
_Avoid_: engine, LLM

**effort**:
How hard a model reasons: `low`, `medium`, `high` or `xhigh`, plus `max` for Claude and `minimal` for the others.
_Avoid_: reasoning level, thinking budget

## Running it

**settings**:
The skill's values (`REVIEW_LOOP_*`, `AI_OFFICE_*`) in the `env` block of `~/.claude/settings.json`, saved by `/review-loop setup` and changed by `/review-loop config`. Options on a run override them for that run.
_Avoid_: config file, preferences

**dry run**:
A run that reviews but posts, pushes and labels nothing, and shows what it would have posted (`--dry-run`).
_Avoid_: test run, preview

**review only**:
A run that reviews each pull request once and doesn't fix (`--review-only`).
_Avoid_: single pass, no-fix mode

**rereview**:
Starting a fresh loop on a pull request that's already approved, by the loop or on GitHub, or that the loop handed off (`--rereview`).
_Avoid_: restart, rerun
