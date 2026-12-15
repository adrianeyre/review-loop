#!/usr/bin/env python3
"""The coder's side of a review-loop round: check out, (agent edits), commit, push, reply.

    fix.py prepare --repo OWNER/REPO --pr N --workdir DIR [--host H]
    fix.py finish  --repo OWNER/REPO --pr N --workdir DIR --round R --coder P [--coder-model M] [--dry-run]
    fix.py run     --repo OWNER/REPO --pr N --workdir DIR --round R [--coder P] [--coder-model M]
                   [--coder-effort E] [--digest FILE] [--dry-run]

Whoever codes (a Claude sub-agent of this session, or any AI provider run as
an agent tool through AI Office), the mechanics are the same and live here,
so no model has to get them right:

- `prepare` clones the repo into DIR (reused between rounds), checks out the
  PR's head branch, and writes the work list, every unresolved reviewer
  finding (thread or un-anchored), to `<git dir>/review-loop/findings.json`.
  It is inside `.git`, so it is never committed.
- The coder edits the code and writes its replies, one per finding, to
  `<git dir>/review-loop/replies.json` (schema: coder-schema.json).
- `finish` commits whatever changed (through the repo's hooks), pushes with a
  plain fast-forward push, and replies on every thread (`Fixed in <sha>: …` or
  `Not changed: …`). It never resolves threads: only the reviewer does.
- `run` does all three for a coder that is not this Claude session: it runs
  the model with providers.run(code=True) in DIR.

Each command prints one JSON line. `finish` and `run` give `result`:
PUSHED, NO_CHANGES, COMMIT_FAILED (exit 4: hooks refused the commit; fix and
run finish again) or BLOCKED (exit 5).
"""
import argparse
import json
import os
import re
import subprocess
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import post_review  # noqa: E402
import providers  # noqa: E402
import review  # noqa: E402

BRIEF_FILE = HERE.parent / "coder-brief.md"
SCHEMA = json.loads((HERE.parent / "coder-schema.json").read_text())
FOLDED_RE = re.compile(r"^- \*\*`([^`]+?):(\S+?)`\*\* (?:—|-) (.*)$")


def emit(obj, code=0):
    print(json.dumps(obj))
    sys.exit(code)


def blocked(reason):
    emit({"result": "BLOCKED", "reason": reason}, 5)


def git(workdir, *args, check=True):
    r = subprocess.run(["git", "-C", str(workdir), *args], capture_output=True, text=True)
    if check and r.returncode != 0:
        raise RuntimeError(f"git {' '.join(args)} failed:\n{(r.stderr or r.stdout).strip()}")
    return r


def state_dir(workdir):
    gd = Path(git(workdir, "rev-parse", "--absolute-git-dir").stdout.strip())
    d = gd / "review-loop"
    d.mkdir(exist_ok=True)
    return d


def gh(*args, **kw):
    try:
        return post_review.gh(*args, **kw)
    except post_review.GhError as e:
        blocked(str(e))


# ---------------------------------------------------------------------------
# the work list

def parse_folded(body):
    """Findings the reviewer couldn't anchor to a diff line, from its review body."""
    out, cur = [], None
    in_section = False
    for line in (body or "").splitlines():
        if line.startswith("### "):
            in_section = line.strip() in ("### Further comments", "### Inline findings")
            cur = None
            continue
        if not in_section:
            continue
        m = FOLDED_RE.match(line)
        if m:
            text = m.group(3).replace(review.FINDING_MARK, "").strip()
            sev = "must-fix" if "[must-fix]" in text else "nit"
            t = re.search(r"\*\*\[[^\]]+\]\*\*\s*\*\*(.+?)\*\*", text)
            cur = {"path": m.group(1), "line": m.group(2), "severity": sev,
                   "title": t.group(1) if t else text[:80], "comment": text}
            out.append(cur)
        elif cur and line.startswith("  "):
            cur["comment"] += "\n" + line.strip()
    return out


def work_list(repo, num):
    threads = [t for t in review.review_threads(repo, num) if review.is_loop_thread(t) and not t["isResolved"]]
    findings = []
    for t in threads:
        posts = t["comments"]["nodes"]
        first = posts[0]
        text = first["body"].replace(review.FINDING_MARK, "").strip()
        ttl = re.search(r"\*\*\[[^\]]+\]\*\*\s*\*\*(.+?)\*\*", text)
        findings.append({
            "id": t["id"], "kind": "thread", "reply_to": first["databaseId"],
            "severity": review.thread_severity(t), "path": t["path"],
            "line": t.get("line") or t.get("originalLine"), "outdated": t["isOutdated"],
            "title": ttl.group(1) if ttl else text.splitlines()[0][:80], "comment": text,
            "conversation": [{"author": (c.get("author") or {}).get("login"), "body": c["body"]} for c in posts[1:]],
        })
    last = max(review.loop_reviews(repo, num), key=lambda r: r["at"] or "", default=None)
    for i, f in enumerate(parse_folded(last["body"] if last else ""), 1):
        findings.append({"id": f"F{i}", "kind": "unanchored", **f})
    return findings, (last or {}).get("body", "")


# ---------------------------------------------------------------------------
# commands

def prepare(args):
    pr = json.loads(gh("pr", "view", str(args.pr), "-R", args.repo, "--json",
                       "state,headRefName,headRefOid,isCrossRepository,maintainerCanModify,title"))
    if pr["state"] != "OPEN":
        blocked(f"PR is {pr['state'].lower()}")
    if pr["isCrossRepository"] and not pr["maintainerCanModify"]:
        blocked("fork branch is not writable (the author hasn't allowed edits by maintainers)")
    wd = Path(args.workdir)
    try:
        if not (wd / ".git").exists():
            wd.parent.mkdir(parents=True, exist_ok=True)
            gh("repo", "clone", args.repo, str(wd), "--", "--filter=blob:none")
        stashed = False
        if git(wd, "status", "--porcelain").stdout.strip():
            git(wd, "stash", "push", "-u", "-m", "review-loop: left over before a round")
            stashed = True
        git(wd, "fetch", "origin")
        r = subprocess.run(["gh", "pr", "checkout", str(args.pr), "-R", args.repo, "--force"], cwd=wd,
                           capture_output=True, text=True, env=post_review.gh_env())
        if r.returncode != 0:
            blocked(f"gh pr checkout failed: {r.stderr.strip()}")
        git(wd, "pull", "--ff-only", check=False)
    except RuntimeError as e:
        blocked(str(e))
    findings, review_body = work_list(args.repo, args.pr)
    head = git(wd, "rev-parse", "HEAD").stdout.strip()
    sd = state_dir(wd)
    (sd / "findings.json").write_text(json.dumps({
        "repo": args.repo, "pr": args.pr, "title": pr["title"], "branch": pr["headRefName"], "head": head,
        "review": review.MARKER_RE.sub("", review_body).strip(), "findings": findings}, indent=2))
    (sd / "replies.json").unlink(missing_ok=True)
    print(json.dumps({"status": "READY", "workdir": str(wd), "head": head, "findings": len(findings),
                      "must_fix": sum(f["severity"] == "must-fix" for f in findings),
                      "findings_file": str(sd / "findings.json"), "replies_file": str(sd / "replies.json"),
                      "stashed": stashed}))
    return findings


def trailer(provider, model):
    if provider == "claude":
        return "Co-Authored-By: Claude <noreply@anthropic.com>"
    return f"Assisted-by: {providers.display(provider)} {model or ''} (review-loop via AI Office)".replace("  ", " ")


def finish(args):
    wd = Path(args.workdir)
    sd = state_dir(wd)
    try:
        work = json.loads((sd / "findings.json").read_text())
    except FileNotFoundError:
        blocked("no findings.json: run `fix.py prepare` first")
    try:
        replies = json.loads((sd / "replies.json").read_text())
    except FileNotFoundError:
        replies = {"replies": [], "summary": "", "checks": ""}
    except json.JSONDecodeError as e:
        blocked(f"replies.json is not valid JSON: {e}")
    by_id = {r.get("id"): r for r in replies.get("replies", []) if isinstance(r, dict)}
    provider = providers.normalise(args.coder) or "claude"
    name = providers.display(provider)

    fixed = [f for f in work["findings"] if by_id.get(f["id"], {}).get("status") == "fixed"]
    try:
        if git(wd, "status", "--porcelain").stdout.strip():
            git(wd, "add", "-A")
            lines = "\n".join(f"- {f['path']}: {by_id[f['id']].get('reply', '').strip()}" for f in fixed)
            msg = f"fix: address review-loop round {args.round} findings\n\n{lines}\n\n{trailer(provider, args.coder_model)}"
            c = git(wd, "commit", "-m", msg, check=False)
            if c.returncode != 0:
                emit({"result": "COMMIT_FAILED", "output": (c.stdout + c.stderr).strip()[-3000:]}, 4)
        changed = git(wd, "rev-parse", "HEAD").stdout.strip() != work["head"]
        pushed = False
        if changed and not args.dry_run:
            p = git(wd, "push", check=False)
            if p.returncode != 0:
                git(wd, "pull", "--no-rebase", "--no-edit", check=False)
                p = git(wd, "push", check=False)
                if p.returncode != 0:
                    blocked(f"push failed: {(p.stderr or p.stdout).strip()[-800:]}")
            pushed = True
        sha = git(wd, "rev-parse", "--short", "HEAD").stdout.strip()
    except RuntimeError as e:
        blocked(str(e))

    def text(f):
        r = by_id.get(f["id"])
        if not r:
            return f"🛠️ {name}: Not addressed this round."
        if r.get("status") == "fixed" and changed:
            return f"🛠️ {name}: Fixed in {sha}: {r.get('reply', '').strip()}"
        if r.get("status") == "fixed":
            return f"🛠️ {name}: Not changed (no code change was made): {r.get('reply', '').strip()}"
        return f"🛠️ {name}: Not changed: {r.get('reply', '').strip()}"

    posts = [(f, text(f)) for f in work["findings"]]
    unanchored = [(f, t) for f, t in posts if f["kind"] == "unanchored"]
    if not args.dry_run:
        for f, t in posts:
            if f["kind"] == "thread":
                post_review.gh("api", f"repos/{args.repo}/pulls/{args.pr}/comments/{f['reply_to']}/replies",
                               "-f", f"body={t}", check=False)
        if unanchored:
            body = f"Review-loop round {args.round} replies:\n\n" + "\n".join(
                f"- `{f['path']}:{f['line']}` {t}" for f, t in unanchored)
            post_review.gh("pr", "comment", str(args.pr), "-R", args.repo, "--body-file", "-", input=body, check=False)

    n_fixed = sum(1 for f in work["findings"] if by_id.get(f["id"], {}).get("status") == "fixed") if changed else 0
    out = {"result": "PUSHED" if changed else "NO_CHANGES", "sha": sha if changed else None,
           "pushed": pushed, "fixed": n_fixed, "declined": len(work["findings"]) - n_fixed,
           "unanswered": sum(1 for f in work["findings"] if f["id"] not in by_id),
           "checks": replies.get("checks", ""), "summary": replies.get("summary", ""), "dry_run": args.dry_run}
    if args.dry_run:
        out["would_post"] = [t for _, t in posts]
    emit(out)


def run(args):
    providers.load_env_file()
    try:
        ids = providers.gateway_models()
        provider, model, effort = providers.role_settings("coder", args.coder, args.coder_model, args.coder_effort)
        if provider == "claude":
            blocked("the Claude coder runs as this session's sub-agent (prepare + finish), not `fix.py run`")
        provider, model = providers.resolve(provider, model, ids)
    except providers.ProviderError as e:
        blocked(str(e))
    args.coder, args.coder_model = provider, model

    # prepare prints its own line; capture it so this command prints one line.
    import contextlib
    import io
    buf = io.StringIO()
    try:
        with contextlib.redirect_stdout(buf):
            findings = prepare(args)
    except SystemExit as e:  # prepare BLOCKED: pass its line on
        print(buf.getvalue().strip().splitlines()[-1])
        sys.exit(e.code)
    if not findings:
        emit({"result": "NO_CHANGES", "reason": "no open findings"})
    sd = state_dir(Path(args.workdir))
    digest = Path(args.digest).read_text() if args.digest else ""
    work = (sd / "findings.json").read_text()
    prompt = (BRIEF_FILE.read_text() +
              f"\n---\n\nREPO: {args.repo}\nPR: {args.pr}\nROUND: {args.round}\nWORKDIR: {args.workdir} "
              f"(your current directory, the PR's head branch checked out)\n\n## Repo standards digest\n"
              f"{digest or '(none)'}\n\n## Your work list (findings.json)\n```json\n{work}\n```\n"
              "\nYou are not this session's Claude sub-agent: don't run fix.py, git commit or git push, and "
              "don't call gh. Edit the files, run the checks, and give your replies as your final answer.")
    for attempt in range(2):
        try:
            ans = providers.run(prompt, provider=provider, model=model, effort=effort, schema=SCHEMA,
                                workdir=args.workdir, code=True, pr=args.pr)
        except providers.ProviderError as e:
            blocked(str(e))
        (sd / "replies.json").write_text(json.dumps(ans, indent=2))
        buf = io.StringIO()
        try:
            with contextlib.redirect_stdout(buf):
                finish(args)
        except SystemExit as e:
            line = buf.getvalue().strip().splitlines()[-1]
            res = json.loads(line)
            if res.get("result") == "COMMIT_FAILED" and attempt == 0:
                prompt += ("\n\nThe repo's commit hooks refused your change:\n```\n" + res.get("output", "") +
                           "\n```\nFix what they report (keep your earlier edits) and answer again.")
                continue
            print(line)
            sys.exit(e.code)


def main():
    providers.load_env_file()
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="cmd", required=True)
    for name in ("prepare", "finish", "run"):
        sp = sub.add_parser(name)
        sp.add_argument("--repo", required=True)
        sp.add_argument("--pr", type=int, required=True)
        sp.add_argument("--workdir", required=True)
        sp.add_argument("--host", default=os.environ.get("GH_HOST") or "github.com")
        if name in ("finish", "run"):
            sp.add_argument("--round", type=int, required=True)
            sp.add_argument("--coder"); sp.add_argument("--coder-model", dest="coder_model")
            sp.add_argument("--dry-run", action="store_true")
        if name == "run":
            sp.add_argument("--coder-effort", dest="coder_effort"); sp.add_argument("--digest")
    args = ap.parse_args()
    post_review.HOST = args.host
    os.environ["GH_HOST"] = args.host
    {"prepare": prepare, "finish": finish, "run": run}[args.cmd](args)


if __name__ == "__main__":
    main()
