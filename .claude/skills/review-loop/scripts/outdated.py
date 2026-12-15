#!/usr/bin/env python3
"""Outdated dependencies: npm packages and GitHub Actions that aren't the latest.

review.py runs this after each review. It reads, at the PR's head:

- every `package.json`: `dependencies`, `devDependencies`,
  `peerDependencies` and `optionalDependencies`, checked against the npm
  registry's `latest` version;
- every workflow and composite action (`.github/workflows/*.yml`,
  `action.yml`): each `uses: owner/repo@ref`, checked against the action's
  latest GitHub release (or its highest version tag).

Which files depends on REVIEW_LOOP_OUTDATED (or --outdated): `changed` (the
default) reads only those the PR adds or changes, `all` every one in the
repo, and `off` nothing.

It posts the result as one PR comment, marked `<!-- review-loop:outdated -->`
and edited in place on later rounds, never a new one each time. The comment
is information only: it never changes the review's verdict and never blocks
an approval. Lookups that fail (a private package, a rate limit) are skipped
and counted, never fatal.

    outdated.py --repo OWNER/REPO --pr N [--host H] [--outdated changed|all|off] [--dry-run]
"""
import argparse
import base64
import json
import os
import re
import sys
import urllib.parse
import urllib.request
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import post_review  # noqa: E402

MARKER = "<!-- review-loop:outdated -->"
MODES = ("changed", "all", "off")
NPM_REGISTRY = os.environ.get("REVIEW_LOOP_NPM_REGISTRY", "https://registry.npmjs.org").rstrip("/")
DEP_FIELDS = ("dependencies", "devDependencies", "peerDependencies", "optionalDependencies")
MANIFEST_RE = re.compile(r"(^|/)package\.json$")
WORKFLOW_RE = re.compile(r"(^\.github/workflows/[^/]+\.ya?ml$|(^|/)action\.ya?ml$)")
USES_RE = re.compile(r"""^\s*-?\s*uses:\s*["']?([^"'\s#]+)["']?\s*(?:#\s*(\S+))?""", re.M)
VERSION_RE = re.compile(r"v?(\d+)(?:\.(\d+))?(?:\.(\d+))?")
SHA_RE = re.compile(r"^[0-9a-f]{40}$")
LEVELS = ("major", "minor", "patch")
MAX_ROWS = 150  # keeps the comment well under GitHub's 65,536-character limit


def version(text):
    """`(major, minor, patch, parts)` from a version or tag, or None; `parts` is how many were given."""
    m = VERSION_RE.fullmatch(text.strip()) if text else None
    if not m:
        return None
    nums = [int(g) if g is not None else None for g in m.groups()]
    given = sum(n is not None for n in nums)
    return (nums[0], nums[1] or 0, nums[2] or 0, given)


def behind(current, latest):
    """How far `current` is behind `latest`, compared at the precision `current` gives, or None."""
    c, l = version(current), version(latest)
    if not c or not l:
        return None
    for i, level in enumerate(LEVELS[: c[3]]):
        if l[i] > c[i]:
            return level
        if l[i] < c[i]:
            return None
    return None


def npm_floor(spec):
    """The lowest version an npm range names (`^1.2.3` → `1.2.3`), or None for tags, URLs and workspaces."""
    spec = spec.strip()
    if not spec or spec in ("*", "latest", "x") or re.match(r"^(workspace|file|link|git|github|http|https|npm|catalog|portal):", spec) \
            or "/" in spec:
        return None
    first = re.split(r"\s*\|\|\s*|\s+-\s+|\s+", spec)[0]
    first = re.sub(r"^[\^~>=<v]+", "", first).replace(".x", ".0").replace(".*", ".0")
    return first if version(first) else None


def http_json(url):
    req = urllib.request.Request(url, headers={"Accept": "application/json", "User-Agent": "review-loop"})
    with urllib.request.urlopen(req, timeout=15) as r:
        return json.load(r)


def npm_latest(name):
    quoted = urllib.parse.quote(name, safe="@")  # @scope/name → @scope%2Fname
    return http_json(f"{NPM_REGISTRY}/{quoted}/latest").get("version")


_ACTION_CACHE = {}


def action_latest(owner_repo):
    """The action's latest release tag, else its highest version tag, or None."""
    if owner_repo in _ACTION_CACHE:
        return _ACTION_CACHE[owner_repo]
    tag = None
    out = post_review.gh("api", f"repos/{owner_repo}/releases/latest", "--jq", ".tag_name", check=False).strip()
    if out and version(out):
        tag = out
    else:
        tags = post_review.gh("api", f"repos/{owner_repo}/tags?per_page=100", "--jq", ".[].name", check=False).split()
        tags = [t for t in tags if version(t) and "-" not in t]
        tag = max(tags, key=lambda t: version(t)[:3], default=None)
    _ACTION_CACHE[owner_repo] = tag
    return tag


def file_at(repo, path, sha):
    out = post_review.gh("api", f"repos/{repo}/contents/{path}?ref={sha}", "--jq", ".content", check=False)
    try:
        return base64.b64decode(out).decode() if out.strip() else None
    except ValueError:
        return None


def files_to_check(repo, num, sha, mode):
    if mode == "all":
        out = post_review.gh("api", f"repos/{repo}/git/trees/{sha}?recursive=1", "--jq",
                             '.tree[] | select(.type=="blob") | .path', check=False)
        paths = out.split()
    else:
        out = post_review.gh("api", "--paginate", f"repos/{repo}/pulls/{num}/files?per_page=100", "--jq",
                             '.[] | select(.status != "removed") | .filename', check=False)
        paths = out.split()
    return [p for p in paths if "node_modules/" not in p and (MANIFEST_RE.search(p) or WORKFLOW_RE.search(p))]


def check(repo, num, sha, mode="changed"):
    """Every outdated npm package and action in the files `mode` names, and how many lookups failed."""
    found, failed, wanted = [], 0, []
    for path in files_to_check(repo, num, sha, mode):
        text = file_at(repo, path, sha)
        if not text:
            continue
        if MANIFEST_RE.search(path):
            try:
                manifest = json.loads(text)
            except ValueError:
                continue
            for field in DEP_FIELDS:
                for name, spec in (manifest.get(field) or {}).items():
                    floor = npm_floor(str(spec))
                    if floor:
                        wanted.append((path, name, str(spec), floor))
        else:
            for ref_text, comment in USES_RE.findall(text):
                if ref_text.startswith(("./", "docker://")) or "@" not in ref_text:
                    continue
                target, ref = ref_text.rsplit("@", 1)
                owner_repo = "/".join(target.split("/")[:2])
                current = comment if SHA_RE.match(ref) else ref  # a SHA pin's version is in its comment
                if not version(current or ""):
                    continue
                latest = action_latest(owner_repo)
                if not latest:
                    failed += 1
                    continue
                level = behind(current, latest)
                if level:
                    shown = f"{ref[:7]}… ({current})" if SHA_RE.match(ref) else ref
                    found.append({"kind": "action", "file": path, "name": target, "current": shown,
                                  "latest": latest, "behind": level})

    def lookup(name):
        try:
            return name, npm_latest(name)
        except Exception:  # private package, network, rate limit: skip, never fail
            return name, None

    with ThreadPoolExecutor(max_workers=8) as pool:
        latest = dict(pool.map(lookup, sorted({name for _, name, _, _ in wanted})))
    for path, name, spec, floor in wanted:
        if latest.get(name) is None:
            failed += 1
            continue
        level = behind(floor, latest[name])
        if level:
            found.append({"kind": "npm", "file": path, "name": name, "current": spec,
                          "latest": latest[name], "behind": level})
    # One row per package and file, however often a workflow names it.
    unique = {(f["kind"], f["file"], f["name"], f["current"]): f for f in found}
    return list(unique.values()), failed


def render(found, failed, mode, sha):
    scope = "the files this PR changes" if mode == "changed" else "the whole repository"
    lines = [MARKER, "## 📦 Dependency versions", "",
             f"Checked npm packages and GitHub Actions in {scope}, at `{sha[:7]}`. "
             "This is information only: **it doesn't affect the review's verdict.**", ""]
    if not found:
        lines.append("✅ Everything checked is on its latest version.")
    for kind, title, head in (("npm", "npm packages", "| Package | File | Current | Latest | Behind |"),
                              ("action", "GitHub Actions", "| Action | File | Current | Latest | Behind |")):
        rows = sorted((f for f in found if f["kind"] == kind), key=lambda f: (LEVELS.index(f["behind"]), f["name"]))
        if rows:
            lines += [f"### {title} ({len(rows)})", "", head, "| --- | --- | --- | --- | --- |"]
            lines += [f"| `{f['name']}` | `{f['file']}` | `{f['current']}` | `{f['latest']}` | {f['behind']} |"
                      for f in rows[:MAX_ROWS]]
            if len(rows) > MAX_ROWS:
                lines.append(f"\n_…and {len(rows) - MAX_ROWS} more, mostly patch and minor releases._")
            lines.append("")
    if failed:
        lines.append(f"_{failed} lookup(s) couldn't be checked (private packages, or the registry didn't answer)._")
    tip = ("`all` to check the whole repository, or `off`" if mode == "changed"
           else "`changed` to check only the files a PR changes, or `off`")
    lines.append(f"\n_Updated by review-loop each round. Set `REVIEW_LOOP_OUTDATED` to {tip} to stop these comments._")
    return "\n".join(lines)


def existing_comment(repo, num):
    out = post_review.gh("api", "--paginate", f"repos/{repo}/issues/{num}/comments?per_page=100", "--jq",
                         f'.[] | select(.body | contains("{MARKER}")) | .id', check=False)
    ids = out.split()
    return ids[-1] if ids else None


def report(repo, num, sha, mode="changed", dry=False):
    """Checks, then posts or updates the comment. Returns a summary; never raises."""
    if mode == "off":
        return {"outdated": None, "mode": "off"}
    try:
        found, failed = check(repo, num, sha, mode)
        body = render(found, failed, mode, sha)
        old = existing_comment(repo, num)
        action = "none"
        if dry:
            action = "would-update" if old else ("would-post" if found else "none")
        elif old:
            post_review.gh("api", "-X", "PATCH", f"repos/{repo}/issues/comments/{old}", "-f", f"body={body}")
            action = "updated"
        elif found:  # nothing outdated and nothing posted before: stay quiet
            post_review.gh("pr", "comment", str(num), "-R", repo, "--body-file", "-", input=body)
            action = "posted"
        out = {"outdated": len(found), "failed_lookups": failed, "mode": mode, "comment": action}
        if dry:
            out["body"] = body
        return out
    except Exception as e:  # the review must never fail because of this
        return {"outdated": None, "mode": mode, "error": str(e)}


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--repo", required=True)
    ap.add_argument("--pr", type=int, required=True)
    ap.add_argument("--host", default=os.environ.get("GH_HOST") or "github.com")
    ap.add_argument("--outdated", choices=MODES, default=os.environ.get("REVIEW_LOOP_OUTDATED") or "changed")
    ap.add_argument("--dry-run", action="store_true")
    args = ap.parse_args()
    post_review.HOST = args.host
    os.environ["GH_HOST"] = args.host
    sha = post_review.gh("api", f"repos/{args.repo}/pulls/{args.pr}", "--jq", ".head.sha").strip()
    print(json.dumps(report(args.repo, args.pr, sha, args.outdated, args.dry_run)))


if __name__ == "__main__":
    main()
