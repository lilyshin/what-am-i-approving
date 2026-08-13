"""[의도] 작성자가 하려던 것의 원재료 수집. 어긋남 판정은 LLM 몫."""
import re

import gitq
from evidence import Finding

TICKET_RE = re.compile(r"\b[A-Z][A-Z0-9]{1,9}-\d+\b")


def collect(repo, base, head, changed_files, ev, *, gh_pr=None):
    log = gitq.run_git(repo, ["log", "--format=%s%n%b", base + ".." + head])
    branch = gitq.run_git(repo, ["rev-parse", "--abbrev-ref", "HEAD"]).strip()
    subjects = gitq.run_git(
        repo, ["log", "--format=%s", base + ".." + head]).splitlines()
    gh_pr = gh_pr or {}
    haystack = " ".join([log, branch, gh_pr.get("title", ""), gh_pr.get("body", "")])
    ev.add(Finding(
        "intent", "intent_data", "raw intent data",
        flag=False, citations=[],
        data={
            "branch": branch,
            "tickets": sorted(set(TICKET_RE.findall(haystack))),
            "commit_subjects": subjects,
            "changed_files": [cf.path for cf in changed_files],
            "pr_title": gh_pr.get("title", ""),
            "pr_body": gh_pr.get("body", ""),
            "linked_issues": [i.get("number") for i in
                              gh_pr.get("closingIssuesReferences", [])],
        },
    ))
