#!/usr/bin/env python3
"""One review round of a GitHub PR by an AI reviewer, through the AI Office gateway.

    review.py setup     [--dry-run]     (save the default settings to ~/.claude/settings.json)
    review.py config    [--coder-model M] [--coder-effort E] [--reviewer P] … [--dry-run]
                        (show the saved settings, or change them; "" or default clears one)
    review.py preflight [--reviewer P] [--reviewer-model M] [--coder P] [--coder-model M]
    review.py status    --repo OWNER/REPO --pr N [--host H]
    review.py review    --repo OWNER/REPO --pr N [--host H] [--digest FILE] [--max-rounds 10] [--outdated changed]
                        [--reviewer P] [--reviewer-model M] [--reviewer-effort high] [--dry-run]
    review.py handoff   --repo OWNER/REPO --pr N [--host H] --reason TEXT [--dry-run]

`review` gathers the PR (metadata, diff, head-version file contents, CI,
every review thread, the last loop review and the conversation since), asks
the reviewer model for a verdict (providers.py: ChatGPT by default, any AI
provider AI Office serves), posts it as a PR review, and resolves the
review-loop threads the reviewer judges addressed. It prints one JSON line and
exits 0 (approved), 2 (changes requested), 3 (could not review) or 1 (error).

The script, not the model, owns the verdict: any must-fix finding, or a prior
must-fix thread the reviewer says is still open, means REQUEST_CHANGES.
Performance and best practice findings are always nits, so they never do.

Every review this posts carries a hidden `<!-- review-loop:round ... -->`
marker, and each hand-off an `<!-- review-loop:end ... -->` marker; `status`
reads them back, so a loop resumes at the right round after an interruption.
`status` also reports `github_approved`: whether GitHub shows the PR as approved
by anyone, so the queue can skip it.

Settings (a flag wins over the environment, which wins over the default;
~/.config/review-loop/env, or $REVIEW_LOOP_ENV_FILE, is read first):
  AI_OFFICE_URL                 (https://ai-office.home)  AI_OFFICE_GATEWAY_KEY (required)
  REVIEW_LOOP_REVIEWER          (chatgpt)                 REVIEW_LOOP_REVIEWER_MODEL
  REVIEW_LOOP_REVIEWER_EFFORT   (high)                    REVIEW_LOOP_MAX_ROUNDS (10)
  REVIEW_LOOP_CODER             (claude)                  REVIEW_LOOP_CODER_MODEL
  REVIEW_LOOP_OUTDATED          (changed)                 changed | all | off: outdated npm packages and
                                                          GitHub Actions, reported in a comment (never the verdict)
  REVIEW_LOOP_INCLUDE_DEPENDABOT (false)                  true: also review PRs by dependabot[bot]
  REVIEWER_GH_TOKEN             post reviews as another GitHub account
  CODEX_BIN / CLAUDE_BIN        the agent tools' binaries
"""
import argparse
import json
import os
import re
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import outdated  # noqa: E402
import post_review  # noqa: E402
import providers  # noqa: E402

DEFAULT_EFFORT = "high"
DEFAULT_MAX_ROUNDS = 10
HANDOFF_LABEL = "needs-human-review"

MAX_DIFF_CHARS = 180_000
MAX_FILE_CHARS = 48_000
MAX_CONTEXT_CHARS = 160_000
LOCKFILE_RE = re.compile(
    r"(^|/)(package-lock\.json|npm-shrinkwrap\.json|pnpm-lock\.yaml|yarn\.lock|bun\.lockb?|go\.sum|"
    r"Cargo\.lock|poetry\.lock|uv\.lock|Pipfile\.lock|Gemfile\.lock|composer\.lock|packages\.lock\.json)$")
MARKER_RE = re.compile(r"<!-- review-loop:(round|end)\s+([^>]*?)\s*-->")
FINDING_MARK = "<!-- review-loop:finding -->"
# Titles of findings that inform but never block, whatever severity the model gives them.
ADVISORY_RE = re.compile(r"\W*(performance|best practice)\s*:", re.I)

PROMPT_FILE = HERE.parent / "reviewer-prompt.md"
SCHEMA = json.loads((HERE.parent / "review-schema.json").read_text())


def die(msg, code=1, **extra):
    print(json.dumps({"verdict": "FAILED", "error": msg, **extra}))
    print(f"review-loop: {msg}", file=sys.stderr)
    sys.exit(code)


def setting(args, flag, env, default=None):
    return getattr(args, flag, None) or os.environ.get(env) or default


def outdated_mode(args):
    mode = (setting(args, "outdated", "REVIEW_LOOP_OUTDATED", "changed") or "changed").lower()
    return mode if mode in outdated.MODES else "changed"


def include_dependabot(args):
    v = os.environ.get("REVIEW_LOOP_INCLUDE_DEPENDABOT", "false")
    return str(v).strip().lower() in ("true", "yes", "on", "1")


def max_rounds(args):
    return int(setting(args, "max_rounds", "REVIEW_LOOP_MAX_ROUNDS", DEFAULT_MAX_ROUNDS))


# ---------------------------------------------------------------------------
# GitHub

def gh(*args, **kw):
    try:
        return post_review.gh(*args, **kw)
    except post_review.GhError as e:
        die(str(e))


def gh_lines(*args):
    return [json.loads(l) for l in gh(*args).splitlines() if l.strip()]


THREADS_QUERY = """
query($owner:String!,$name:String!,$n:Int!,$cursor:String){
  repository(owner:$owner,name:$name){ pullRequest(number:$n){
    reviewThreads(first:100, after:$cursor){
      pageInfo{ hasNextPage endCursor }
      nodes{ id isResolved isOutdated path line originalLine
        comments(first:50){ nodes{ databaseId author{login} body createdAt } } } } } } }"""


def review_threads(repo, num):
    owner, name = repo.split("/", 1)
    threads, cursor = [], None
    while True:
        args = ["api", "graphql", "-f", f"query={THREADS_QUERY}", "-F", f"owner={owner}",
                "-F", f"name={name}", "-F", f"n={num}"]
        if cursor:
            args += ["-f", f"cursor={cursor}"]
        data = json.loads(gh(*args))["data"]["repository"]["pullRequest"]["reviewThreads"]
        threads += data["nodes"]
        if not data["pageInfo"]["hasNextPage"]:
            return threads
        cursor = data["pageInfo"]["endCursor"]


def is_loop_thread(t):
    first = (t["comments"]["nodes"] or [{}])[0]
    return FINDING_MARK in (first.get("body") or "")


def thread_severity(t):
    first = (t["comments"]["nodes"] or [{}])[0].get("body") or ""
    return "must-fix" if "**[must-fix]**" in first else "nit"


def finding_severity(f):
    """A new finding's severity. Performance and best practice findings are always nits: they never block."""
    if ADVISORY_RE.match(f.get("title") or ""):
        return "nit"
    return "must-fix" if f.get("severity") == "must-fix" else "nit"


def resolve_thread(thread_id):
    post_review.gh("api", "graphql", "-f",
                   "query=mutation($id:ID!){resolveReviewThread(input:{threadId:$id}){thread{isResolved}}}",
                   "-f", f"id={thread_id}")


DECISION_QUERY = """
query($owner:String!,$name:String!,$n:Int!){
  repository(owner:$owner,name:$name){ pullRequest(number:$n){ reviewDecision } } }"""


def github_approved(repo, num):
    """True when GitHub shows the PR as approved, by anyone. Where branch protection requires
    reviews, that's GitHub's review decision. Otherwise the decision is empty, so go by each
    person's latest approve or request-changes review: approved if any approve and none request
    changes."""
    owner, name = repo.split("/", 1)
    pr = json.loads(gh("api", "graphql", "-f", f"query={DECISION_QUERY}", "-F", f"owner={owner}",
                       "-F", f"name={name}", "-F", f"n={num}"))["data"]["repository"]["pullRequest"]
    if pr.get("reviewDecision"):
        return pr["reviewDecision"] == "APPROVED"
    latest = {}
    for r in gh_lines("api", "--paginate", f"repos/{repo}/pulls/{num}/reviews?per_page=100",
                      "--jq", ".[] | {user: .user.login, state}"):
        if r.get("state") in ("APPROVED", "CHANGES_REQUESTED", "DISMISSED"):
            latest[r.get("user")] = r["state"]
    return "APPROVED" in latest.values() and "CHANGES_REQUESTED" not in latest.values()

def loop_reviews(repo, num):
    revs = gh_lines("api", "--paginate", f"repos/{repo}/pulls/{num}/reviews?per_page=100",
                    "--jq", ".[] | {at: .submitted_at, body, user: .user.login}")
    return [r for r in revs if "<!-- review-loop:round" in (r.get("body") or "")]


# ---------------------------------------------------------------------------
# loop state

def loop_state(repo, num):
    """Read the review-loop markers back off the PR."""
    events = gh_lines("api", "--paginate", f"repos/{repo}/pulls/{num}/reviews?per_page=100",
                      "--jq", ".[] | {at: .submitted_at, body}")
    events += gh_lines("api", "--paginate", f"repos/{repo}/issues/{num}/comments?per_page=100",
                       "--jq", ".[] | {at: .created_at, body}")
    events.sort(key=lambda e: e.get("at") or "")
    rounds, state, last = 0, "none", {}
    for e in events:
        for kind, attrs in MARKER_RE.findall(e.get("body") or ""):
            kv = dict(p.split("=", 1) for p in attrs.split() if "=" in p)
            if kind == "round":
                rounds += 1
                last = {**kv, "at": e.get("at")}
                if kv.get("verdict") == "APPROVE":
                    state, rounds = "approved", 0
                else:
                    state = "in_progress"
            else:  # end (hand-off)
                state, rounds, last = "handed_off", 0, {**kv, "at": e.get("at")}
    return {"state": state, "rounds_done": rounds, "next_round": rounds + 1, "last": last}


# ---------------------------------------------------------------------------
# context

def shape_diff(diff):
    chunks = re.split(r"^(?=diff --git )", diff, flags=re.M)
    stubbed, kept = [], []
    for ch in chunks:
        m = re.match(r"^diff --git a/(.+?) b/(.+)$", ch, flags=re.M)
        if not m:
            kept.append(ch); continue
        a, b = m.group(1), m.group(2)
        deleted = re.search(r"^\+\+\+ /dev/null$", ch, flags=re.M) is not None
        lock = LOCKFILE_RE.search(b) is not None
        binary = re.search(r"^Binary files ", ch, flags=re.M) is not None
        if not (deleted or lock or binary):
            kept.append(ch); continue
        reason = "deleted" if deleted else "lockfile" if lock else "binary"
        shown = a if deleted else b
        stubbed.append({"path": shown, "reason": reason, "lines": ch.count("\n")})
        kept.append(f"diff --git a/{a} b/{b}\n# {reason}: {shown} ({ch.count(chr(10))} diff lines omitted)\n")
    return "".join(kept), stubbed


def gather(repo, num):
    pr = json.loads(gh("api", f"repos/{repo}/pulls/{num}"))
    diff, stubbed = shape_diff(gh("pr", "diff", str(num), "-R", repo))
    truncated = len(diff) > MAX_DIFF_CHARS
    if truncated:
        diff = diff[:MAX_DIFF_CHARS]
    files = gh_lines("api", "--paginate", f"repos/{repo}/pulls/{num}/files?per_page=100",
                     "--jq", ".[] | {filename, status}")
    contents, budget = [], 0 if truncated else MAX_CONTEXT_CHARS
    for f in files:
        if budget <= 0 or f["status"] == "removed" or LOCKFILE_RE.search(f["filename"]):
            continue
        body = post_review.gh("api", f"repos/{repo}/contents/{f['filename']}?ref={pr['head']['sha']}",
                              "-H", "Accept: application/vnd.github.raw+json", check=False)
        if body and len(body) <= MAX_FILE_CHARS and "\x00" not in body:
            contents.append((f["filename"], body)); budget -= len(body)
    checks = post_review.gh("pr", "checks", str(num), "-R", repo, check=False).strip()
    last_review = max(loop_reviews(repo, num), key=lambda r: r["at"] or "", default=None)
    convo = []
    if last_review:
        convo = [c for c in gh_lines("api", "--paginate", f"repos/{repo}/issues/{num}/comments?per_page=100",
                                     "--jq", ".[] | {at: .created_at, body, user: .user.login}")
                 if (c.get("at") or "") > (last_review["at"] or "")]
    return {"pr": pr, "diff": diff, "truncated": truncated, "stubbed": stubbed, "contents": contents,
            "checks": checks, "threads": review_threads(repo, num), "last_review": last_review, "convo": convo}


def render_thread(t):
    state = "RESOLVED" if t["isResolved"] else "OUTDATED" if t["isOutdated"] else "open"
    loc = f"{t['path']}:{t.get('line') or t.get('originalLine') or '?'}"
    posts = "\n".join(f"  {(c.get('author') or {}).get('login', '?')}: "
                      + (c.get("body") or "").replace(FINDING_MARK, "").strip().replace("\n", "\n    ")
                      for c in t["comments"]["nodes"])
    return f"- thread_id={t['id']} [{state}] {loc}\n{posts}"


def render_prompt(ctx, digest, rnd, rounds, reviewer, coder):
    pr = ctx["pr"]
    p = [PROMPT_FILE.read_text()
         .replace("{{REVIEWER}}", reviewer).replace("{{CODER}}", coder), "\n---\n"]
    p.append(f"# Pull request {pr['base']['repo']['full_name']}#{pr['number']}: {pr['title']}")
    p.append(f"Branch: {pr['head']['ref']} -> {pr['base']['ref']} | Author: {pr['user']['login']} | "
             f"Head: {pr['head']['sha']}")
    p.append(f"Review round: {rnd} of at most {rounds}.")
    p.append(f"\n## Description\n{pr.get('body') or '(none)'}")
    p.append(f"\n## Repo standards digest\n{digest or '(none gathered: judge on correctness, breakage, security and tests, with performance and good coding practice as nits)'}")
    p.append(f"\n## CI checks\n{ctx['checks'] or '(none reported)'}")
    loop = [t for t in ctx["threads"] if is_loop_thread(t)]
    other = [t for t in ctx["threads"] if not is_loop_thread(t)]
    if loop:
        p.append("\n## Prior review-loop threads (this is a re-review)\n"
                 "Give a `prior_threads` entry for EVERY unresolved thread below, by its thread_id.")
        p += [render_thread(t) for t in loop]
    if ctx.get("last_review"):
        lr = ctx["last_review"]
        p.append(f"\n## Your previous review-loop review ({lr['at']})\n"
                 "Findings under \"Further comments\" or \"Inline findings\" had no diff line to anchor to, so "
                 "they have no thread: if one is still unaddressed and must-fix, raise it again as a new finding.\n"
                 + MARKER_RE.sub("", lr.get("body") or "").replace(FINDING_MARK, "").strip())
    if ctx.get("convo"):
        p.append("\n## PR conversation since that review (the coder answers un-anchored findings here)")
        for cm in ctx["convo"]:
            p.append(f"- {cm.get('user')} ({cm.get('at')}):\n  " + (cm.get("body") or "").replace("\n", "\n  "))
    if other:
        p.append("\n## Other review threads (humans or other tools; context only, never in prior_threads)")
        p += [render_thread(t) for t in other]
    if ctx["stubbed"]:
        p.append("\n## Files reduced to one-line stubs in the diff (nothing reviewable)\n" +
                 "\n".join(f"- {s['path']} ({s['reason']}, {s['lines']} lines)" for s in ctx["stubbed"]))
    note = (" (TRUNCATED: review what is shown, say so, and answer cannot_review if the unseen part could "
            "hide a must-fix)") if ctx["truncated"] else ""
    p.append(f"\n## Diff{note}\n```diff\n{ctx['diff']}\n```")
    if ctx["contents"]:
        p.append("\n## Full head-version contents of changed files (context)")
        for path, body in ctx["contents"]:
            p.append(f"\n### {path}\n```\n{body}\n```")
    return "\n".join(p)


# ---------------------------------------------------------------------------
# commands

def resolved(args, role):
    """(provider, model, effort) for 'reviewer' or 'coder': flags, then settings, then defaults."""
    return providers.role_settings(role, getattr(args, role, None), getattr(args, f"{role}_model", None),
                                   getattr(args, f"{role}_effort", None))


def cmd_preflight(args):
    try:
        ids = providers.gateway_models()
        rp, rm, re_ = resolved(args, "reviewer")
        rp, rm = providers.resolve(rp, rm, ids)
        providers.check_tool(providers.tool_for(rp))
        cp, cm, ce = resolved(args, "coder")
        # Claude codes as a sub-agent of this Claude Code session; every other provider runs
        # as an agent tool through AI Office (fix.py run).
        in_session = cp == "claude"
        if not in_session:
            cp, cm = providers.resolve(cp, cm, ids)
            providers.check_tool(providers.tool_for(cp))
    except providers.ProviderError as e:
        die(str(e))
    warnings = []
    for m in (rm, None if in_session else cm):
        if m and ids and m not in ids:
            warnings.append(f"{m} is not in AI Office's model list")
    if rp == cp:
        warnings.append(f"the reviewer and the coder are both {providers.display(rp)}: the loop works best "
                        "when a different model reviews")
    url, _ = providers.gateway()
    print(json.dumps({
        "ok": True, "gateway": url, "gateway_settings_from": providers.config_source(),
        "settings_missing": providers.missing_settings(), "max_rounds": max_rounds(args),
        "reviewer": {"provider": rp, "name": providers.display(rp), "model": rm, "effort": re_,
                     "tool": providers.tool_for(rp)},
        "coder": {"provider": cp, "name": providers.display(cp), "model": cm, "effort": ce,
                  "tool": "in-session Claude sub-agent" if in_session else providers.tool_for(cp)},
        "warnings": warnings,
        "models_by_provider": {p: [i for i in ids if providers.provider_of(i) == p]
                               for p in providers.PROVIDERS if any(providers.provider_of(i) == p for i in ids)},
    }))


def cmd_setup(args):
    try:
        print(json.dumps(providers.save_default_settings(dry_run=args.dry_run)))
    except providers.ProviderError as e:
        die(str(e))


CONFIG_FIELDS = ("reviewer", "reviewer_model", "reviewer_effort", "coder", "coder_model", "coder_effort",
                 "max_rounds", "parallel", "url", "outdated", "include_dependabot")


def cmd_config(args):
    """Show the saved settings, or change some (`--coder-model sonnet --coder-effort xhigh`)."""
    changes = {f: getattr(args, f) for f in CONFIG_FIELDS if getattr(args, f) is not None}
    try:
        if not changes:
            r, c = resolved(args, "reviewer"), resolved(args, "coder")
            print(json.dumps({"file": str(providers.claude_settings_path()), "saved": providers.saved_settings(),
                              "effective": {"reviewer": {"provider": r[0], "model": r[1] or "(provider default)",
                                                         "effort": r[2]},
                                            "coder": {"provider": c[0],
                                                      "model": c[1] or ("(this session's)" if c[0] == "claude"
                                                                        else "(provider default)"),
                                                      "effort": os.environ.get("REVIEW_LOOP_CODER_EFFORT") or (
                                                          "(this session's)" if c[0] == "claude" else c[2])},
                                            "max_rounds": max_rounds(args),
                                            "outdated": outdated_mode(args),
                                            "include_dependabot": include_dependabot(args)},
                              "gateway_key": providers.gateway_key_status()}))
            return
        print(json.dumps(providers.update_settings(changes, dry_run=args.dry_run)))
    except providers.ProviderError as e:
        die(str(e))


def cmd_status(args):
    st = loop_state(args.repo, args.pr)
    pr = json.loads(gh("api", f"repos/{args.repo}/pulls/{args.pr}"))
    st.update(head_sha=pr["head"]["sha"], pr_state=pr["state"], draft=pr.get("draft"),
              author=pr["user"]["login"], head_repo=(pr["head"].get("repo") or {}).get("full_name"),
              maintainer_can_modify=pr.get("maintainer_can_modify"),
              github_approved=github_approved(args.repo, args.pr))
    print(json.dumps(st))


def cmd_review(args):
    rounds = max_rounds(args)
    try:
        ids = providers.gateway_models()
        provider, model, effort = resolved(args, "reviewer")
        provider, model = providers.resolve(provider, model, ids)
    except providers.ProviderError as e:
        die(str(e))
    name = providers.display(provider)
    coder_provider = resolved(args, "coder")[0]
    st = loop_state(args.repo, args.pr)
    rnd = st["next_round"]
    digest = Path(args.digest).read_text() if args.digest else ""
    ctx = gather(args.repo, args.pr)
    prompt = render_prompt(ctx, digest, rnd, rounds, name, providers.display(coder_provider))
    try:
        ans = providers.run(prompt, provider=provider, model=model, effort=effort, schema=SCHEMA, pr=args.pr)
    except providers.ProviderError as e:
        die(str(e), round=rnd)
    if ans.get("verdict") not in ("approve", "request_changes", "cannot_review"):
        die(f"bad verdict from {name}: {ans.get('verdict')}", round=rnd)
    findings = [f for f in ans.get("findings") or [] if isinstance(f, dict) and f.get("path")]
    prior = [pt for pt in ans.get("prior_threads") or [] if isinstance(pt, dict)]

    loop_threads = {t["id"]: t for t in ctx["threads"] if is_loop_thread(t) and not t["isResolved"]}
    verdicts = {pt["thread_id"]: pt for pt in prior if pt.get("thread_id") in loop_threads}
    still_open_mf = [tid for tid, t in loop_threads.items() if thread_severity(t) == "must-fix"
                     and verdicts.get(tid, {}).get("status", "still_open") == "still_open"]
    to_resolve = [tid for tid, v in verdicts.items() if v.get("status") in ("addressed", "withdrawn")]

    for f in findings:
        f["severity"] = finding_severity(f)
    must = [f for f in findings if f["severity"] == "must-fix"]
    nits = [f for f in findings if f["severity"] == "nit"]
    event = ("COMMENT" if ans["verdict"] == "cannot_review" else
             "REQUEST_CHANGES" if must or still_open_mf else "APPROVE")

    comments = [{"path": f["path"], "line": f.get("line"), "side": f.get("side") or "RIGHT",
                 "body": f"{FINDING_MARK}\n**[{f['severity']}]** **{(f.get('title') or '').strip()}**"
                         f"\n\n{f.get('comment', '')}"} for f in findings]
    sha = ctx["pr"]["head"]["sha"]
    body = [f"## 🤖 {name} review: round {rnd} of {rounds}",
            f"_Model `{model}` via AI Office · effort {effort} · head `{sha[:7]}`_\n",
            (ans.get("summary") or "").strip()]
    if must:
        body.append("\n**Must fix:**\n" + "\n".join(f"- `{f['path']}:{f.get('line')}` {f.get('title', '')}" for f in must))
    if still_open_mf:
        body.append("\n**Earlier must-fix findings still open:**\n" + "\n".join(
            f"- `{loop_threads[t]['path']}:{loop_threads[t].get('line') or loop_threads[t].get('originalLine')}` "
            f"{verdicts.get(t, {}).get('note') or '(not addressed)'}" for t in still_open_mf))
    if to_resolve:
        body.append("\n**Resolved since last round:**\n" + "\n".join(
            f"- `{loop_threads[t]['path']}`: {(verdicts[t].get('note') or '').strip() or verdicts[t]['status']}"
            for t in to_resolve))
    if ctx["truncated"]:
        body.append("\n_The diff was too large to send whole; only the first part was reviewed._")
    body.append(f"\n_Verdict: **{event}**._\n<!-- review-loop:round n={rnd} verdict={event} "
                f"reviewer={provider} model={model} sha={sha} -->")

    review = {"host": args.host, "repo": args.repo, "number": args.pr, "event": event,
              "commit_id": sha, "body": "\n".join(body), "comments": comments}
    try:
        res = post_review.post(review, dry=args.dry_run)
    except post_review.GhError as e:
        die(f"posting the review failed: {e}", round=rnd)
    # Outdated npm packages and GitHub Actions: one comment, updated each round, never part of the verdict.
    deps = outdated.report(args.repo, args.pr, sha, outdated_mode(args), dry=args.dry_run)
    resolved_n = 0
    if not args.dry_run:
        for tid in to_resolve:
            try:
                resolve_thread(tid); resolved_n += 1
            except post_review.GhError:
                print(f"review-loop: could not resolve thread {tid}", file=sys.stderr)

    headline = (must[0].get("title") if must else
                f"{len(still_open_mf)} earlier must-fix still open" if still_open_mf else "—")
    out = {"verdict": {"APPROVE": "APPROVED", "REQUEST_CHANGES": "CHANGES_REQUESTED", "COMMENT": "COMMENTED"}[event],
           "round": rnd, "max_rounds": rounds, "reviewer": name, "model": model,
           "must_fix": len(must), "still_open": len(still_open_mf), "nits": len(nits), "resolved": resolved_n,
           "inline": res["inline"], "folded": res["folded"], "downgraded_to_comment": res["downgraded"],
           "url": res.get("url"), "head_sha": sha, "headline": headline, "dry_run": args.dry_run,
           "outdated": deps.get("outdated"), "outdated_comment": deps.get("comment")}
    if args.dry_run:
        print(json.dumps(res["payload"], indent=2), file=sys.stderr)
        if deps.get("body"):
            print(deps["body"], file=sys.stderr)
    print(json.dumps(out))
    sys.exit({"APPROVE": 0, "REQUEST_CHANGES": 2, "COMMENT": 3}[event])


def cmd_handoff(args):
    st = loop_state(args.repo, args.pr)
    slug = re.sub(r"[^a-z0-9-]+", "-", args.reason.lower()).strip("-")[:40]
    body = (f"## 🙋 Human review needed\n\n{args.reason}\n\n"
            f"The review loop stopped after {st['rounds_done']} round(s) without an approval. Open review-loop "
            f"threads on this PR say what is still in dispute. Run `/review-loop` with `--rereview` to start a "
            f"fresh loop once a human has weighed in.\n"
            f"<!-- review-loop:end reason={slug} rounds={st['rounds_done']} -->")
    if args.dry_run:
        print(json.dumps({"handed_off": False, "dry_run": True, "body": body})); return
    gh("label", "create", HANDOFF_LABEL, "-R", args.repo, "--color", "D93F0B",
       "--description", "The review loop could not get an approval; a human should review", "--force")
    gh("pr", "edit", str(args.pr), "-R", args.repo, "--add-label", HANDOFF_LABEL)
    url = gh("pr", "comment", str(args.pr), "-R", args.repo, "--body-file", "-", input=body).strip()
    print(json.dumps({"handed_off": True, "label": HANDOFF_LABEL, "comment": url}))


def add_role_flags(sp, role):
    sp.add_argument(f"--{role}", dest=role)
    sp.add_argument(f"--{role}-model", dest=f"{role}_model")
    sp.add_argument(f"--{role}-effort", dest=f"{role}_effort")


def main():
    providers.load_env_file()
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="cmd", required=True)
    pf = sub.add_parser("preflight")
    add_role_flags(pf, "reviewer"); add_role_flags(pf, "coder")
    pf.add_argument("--max-rounds", type=int)
    su = sub.add_parser("setup", help="save the default settings to ~/.claude/settings.json (missing keys only)")
    su.add_argument("--dry-run", action="store_true")
    co = sub.add_parser("config", help="show the saved settings, or change them in ~/.claude/settings.json")
    add_role_flags(co, "reviewer"); add_role_flags(co, "coder")
    co.add_argument("--max-rounds"); co.add_argument("--parallel"); co.add_argument("--url")
    co.add_argument("--outdated", help="changed, all or off")
    co.add_argument("--include-dependabot", dest="include_dependabot", metavar="BOOL",
                    help="true to also review PRs by dependabot[bot], false (the default) to skip them")
    co.add_argument("--dry-run", action="store_true")
    for name in ("status", "review", "handoff"):
        sp = sub.add_parser(name)
        sp.add_argument("--repo", required=True)
        sp.add_argument("--pr", type=int, required=True)
        sp.add_argument("--host", default=os.environ.get("GH_HOST") or "github.com")
        if name == "review":
            add_role_flags(sp, "reviewer")
            sp.add_argument("--coder", dest="coder")
            sp.add_argument("--digest"); sp.add_argument("--max-rounds", type=int)
            sp.add_argument("--outdated", choices=outdated.MODES)
            sp.add_argument("--dry-run", action="store_true")
        if name == "handoff":
            sp.add_argument("--reason", required=True); sp.add_argument("--dry-run", action="store_true")
    args = ap.parse_args()
    post_review.HOST = getattr(args, "host", None) or "github.com"
    os.environ["GH_HOST"] = post_review.HOST
    {"preflight": cmd_preflight, "setup": cmd_setup, "config": cmd_config, "status": cmd_status, "review": cmd_review, "handoff": cmd_handoff}[args.cmd](args)


if __name__ == "__main__":
    main()
