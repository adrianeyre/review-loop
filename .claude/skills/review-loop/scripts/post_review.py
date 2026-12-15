#!/usr/bin/env python3
"""Post a GitHub PR review with inline comments, safely.

Usage: post_review.py review.json [--dry-run]

review.json:
{
  "host": "github.com",            (optional; a GitHub Enterprise host otherwise)
  "repo": "owner/name",
  "number": 123,
  "event": "APPROVE" | "REQUEST_CHANGES" | "COMMENT",
  "body": "Summary markdown",
  "commit_id": "<sha>",            (optional; defaults to the PR's current head)
  "comments": [ {"path": "src/x.ts", "line": 42, "side": "RIGHT", "body": "..."} ]
}

GitHub rejects the WHOLE review (422) if any inline comment targets a line that
isn't in the diff. This script checks every comment against the PR's patch
hunks first and folds any that don't fit into the review body instead, and if
GitHub still answers 422 it posts again with every comment folded in, so the
review always posts. It pins the review to the head SHA and downgrades
APPROVE/REQUEST_CHANGES to COMMENT on the poster's own PRs (GitHub forbids
those there).

If REVIEWER_GH_TOKEN is set, every gh call runs as that account (GH_TOKEN), so
reviews can come from a separate reviewer account, which GitHub needs before an
approval on your own PRs counts.
"""
import json
import os
import re
import subprocess
import sys

HOST = "github.com"


class GhError(RuntimeError):
    pass


def gh_env(host=None):
    env = {**os.environ, "GH_HOST": host or HOST}
    if os.environ.get("REVIEWER_GH_TOKEN"):
        env["GH_TOKEN"] = os.environ["REVIEWER_GH_TOKEN"]
    return env


def gh(*args, input=None, host=None, check=True):
    r = subprocess.run(["gh", *args], input=input, capture_output=True, text=True, env=gh_env(host))
    if r.returncode != 0 and check:
        raise GhError(f"gh {' '.join(args[:3])} … failed:\n{r.stderr.strip()}")
    return r.stdout


def valid_lines(patch):
    """Return {'RIGHT': set(new line nos), 'LEFT': set(old line nos)} commentable in a patch."""
    right, left = set(), set()
    old = new = 0
    for ln in (patch or "").splitlines():
        m = re.match(r"^@@ -(\d+)(?:,\d+)? \+(\d+)(?:,\d+)? @@", ln)
        if m:
            old, new = int(m.group(1)), int(m.group(2))
            continue
        if ln.startswith("+"):
            right.add(new); new += 1
        elif ln.startswith("-"):
            left.add(old); old += 1
        elif ln.startswith("\\"):
            continue
        else:
            right.add(new); left.add(old); old += 1; new += 1
    return {"RIGHT": right, "LEFT": left}


def post(review, dry=False):
    """Post `review` (the dict described above). Returns a result dict."""
    global HOST
    HOST = review.get("host") or os.environ.get("GH_HOST") or "github.com"
    repo, num = review["repo"], int(review["number"])
    event = review.get("event", "COMMENT").upper()
    body = review.get("body", "").strip()
    downgraded = False

    pr = json.loads(gh("api", f"repos/{repo}/pulls/{num}"))
    me = gh("api", "user", "--jq", ".login").strip()
    if pr["user"]["login"] == me and event != "COMMENT":
        body = f"_(Verdict **{event}**, posted as a comment because GitHub doesn't allow that on your own PR.)_\n\n" + body
        event, downgraded = "COMMENT", True

    # one JSON object per line; works on gh versions without --slurp
    out = gh("api", "--paginate", f"repos/{repo}/pulls/{num}/files?per_page=100", "--jq", ".[] | {filename, patch}")
    files = [json.loads(l) for l in out.splitlines() if l.strip()]
    lines_by_path = {f["filename"]: valid_lines(f.get("patch")) for f in files}

    inline, orphans = [], []
    for c in review.get("comments", []):
        side = (c.get("side") or "RIGHT").upper()
        try:
            line = int(c["line"])
        except (TypeError, ValueError, KeyError):
            orphans.append(c); continue
        if c.get("path") in lines_by_path and line in lines_by_path[c["path"]][side]:
            item = {"path": c["path"], "line": line, "side": side, "body": c["body"]}
            sl = c.get("start_line")
            if sl and int(sl) in lines_by_path[c["path"]][side] and int(sl) < line:
                item["start_line"], item["start_side"] = int(sl), side
            inline.append(item)
        else:
            orphans.append(c)

    def fold(cs):
        return "\n".join(f"- **`{c.get('path')}:{c.get('line')}`** — "
                         + c["body"].replace("<!-- review-loop:finding -->", "").strip().replace("\n\n", "\n  ")
                         for c in cs)

    if orphans:
        body += "\n\n### Further comments\n" + fold(orphans)
    if not body:
        body = "LGTM — no changes needed." if event == "APPROVE" else "See inline comments."

    payload = {"commit_id": review.get("commit_id") or pr["head"]["sha"], "event": event, "body": body, "comments": inline}
    result = {"repo": repo, "number": num, "event": event, "downgraded": downgraded,
              "inline": len(inline), "folded": len(orphans), "reviewer": me}
    if dry:
        result.update(dry_run=True, payload=payload)
        return result
    try:
        out = json.loads(gh("api", "-X", "POST", f"repos/{repo}/pulls/{num}/reviews", "--input", "-",
                            input=json.dumps(payload)))
    except GhError as e:
        if "422" not in str(e) or not inline:
            raise
        # Anchor rejection safety net: fold every inline comment into the body.
        payload["body"] = body + "\n\n### Inline findings\n" + fold(inline)
        payload["comments"] = []
        out = json.loads(gh("api", "-X", "POST", f"repos/{repo}/pulls/{num}/reviews", "--input", "-",
                            input=json.dumps(payload)))
        result["folded"] += result["inline"]; result["inline"] = 0
    result.update(state=out.get("state"), url=out.get("html_url"), review_id=out.get("id"))
    return result


def main():
    if len(sys.argv) < 2:
        sys.exit(__doc__)
    dry = "--dry-run" in sys.argv
    review = json.load(open(sys.argv[1]))
    try:
        r = post(review, dry)
    except GhError as e:
        sys.exit(str(e))
    if dry:
        print(json.dumps(r["payload"], indent=2))
        print(f"\n[dry-run] {r['repo']}#{r['number']}: {r['event']}, {r['inline']} inline, {r['folded']} folded into body")
    else:
        print(f"{r['repo']}#{r['number']}: {r.get('state')} — {r['inline']} inline, {r['folded']} folded into body — {r.get('url')}")


if __name__ == "__main__":
    main()
