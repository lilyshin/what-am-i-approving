"""수집 총괄: 입력 판별 → 수집기 4개 → evidence.json."""
import argparse
import json
import shutil
import subprocess

import diffq
import gitq
import intent
import precedent
import radius
import shape
from evidence import Evidence

FILE_CAP = 60


def load_gh_pr(repo, pr):
    if not shutil.which("gh"):
        return None
    proc = subprocess.run(
        ["gh", "pr", "view", str(pr), "--json",
         "title,body,baseRefName,headRefName,closingIssuesReferences"],
        cwd=repo, capture_output=True, text=True)
    if proc.returncode != 0:
        return None
    try:
        return json.loads(proc.stdout)
    except json.JSONDecodeError:
        return None


def resolve_base(repo, explicit=None, gh_pr=None):
    candidates = []
    if explicit:
        candidates.append(explicit)
    if gh_pr and gh_pr.get("baseRefName"):
        candidates.append("origin/" + gh_pr["baseRefName"])
        candidates.append(gh_pr["baseRefName"])
    candidates += ["origin/main", "origin/master", "main", "master"]
    for cand in candidates:
        try:
            return gitq.run_git(repo, ["merge-base", cand, "HEAD"]).strip()
        except RuntimeError:
            continue
    raise SystemExit("cannot determine base ref; pass --base explicitly")


def _cap_files(files, ev):
    if len(files) <= FILE_CAP:
        return files, ""

    def rank(cf):
        is_test = any(h in cf.path.lower() for h in ("test", "spec"))
        churn = sum(h.old_len + h.new_len for h in cf.hunks)
        return (is_test, -churn)

    kept = sorted(files, key=rank)[:FILE_CAP]
    kept_paths = {cf.path for cf in kept}
    for cf in files:
        if cf.path not in kept_paths:
            ev.suppress("shape", "over file cap", path=cf.path)
    return kept, "analyzed {} of {} files".format(FILE_CAP, len(files))


def run(repo, pr=None, base=None):
    gh_pr = load_gh_pr(repo, pr) if pr else None
    base_sha = resolve_base(repo, explicit=base, gh_pr=gh_pr)
    head = gitq.run_git(repo, ["rev-parse", "HEAD"]).strip()
    shallow = gitq.run_git(
        repo, ["rev-parse", "--is-shallow-repository"]).strip() == "true"
    ev = Evidence(meta={
        "mode": "pr" if gh_pr else "local",
        "base": base_sha, "head": head, "shallow": shallow, "coverage": "",
    })
    files = diffq.diff_files(repo, base_sha, head)
    files, coverage = _cap_files(files, ev)
    ev.meta["coverage"] = coverage
    symbols = set()
    for cf in files:
        symbols |= diffq.changed_symbols(cf)
    intent.collect(repo, base_sha, head, files, ev, gh_pr=gh_pr)
    shape.collect(repo, base_sha, files, ev)
    radius.collect(repo, head, files, symbols, ev)
    precedent.collect(repo, base_sha, files, ev)
    return ev


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("--repo", default=".")
    ap.add_argument("--pr")
    ap.add_argument("--base")
    ap.add_argument("--out", default="evidence.json")
    args = ap.parse_args(argv)
    ev = run(args.repo, pr=args.pr, base=args.base)
    with open(args.out, "w", encoding="utf-8") as f:
        f.write(ev.to_json())
    flagged = sum(1 for x in ev.findings if x.flag)
    print("evidence written to {} ({} findings, {} flagged, {} suppressed)".format(
        args.out, len(ev.findings), flagged, len(ev.suppressed)))
    if ev.meta["shallow"]:
        print("warning: shallow clone — history sections are limited; "
              "consider `git fetch --unshallow`")
    if ev.meta["coverage"]:
        print("warning: " + ev.meta["coverage"])


if __name__ == "__main__":
    main()
