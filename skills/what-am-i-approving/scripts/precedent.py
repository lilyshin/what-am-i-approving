"""[전례] 건드린 라인 범위의 과거 revert·핫픽스."""
import re

import gitq
from evidence import Citation, Finding

REVERT_SUBJECT_RE = re.compile(
    r"(?i)^revert\b|\brevert(?:s|ed)?\b|핫픽스|hotfix|롤백|rollback")
REVERTS_BODY_RE = re.compile(r"This reverts commit ([0-9a-f]{7,40})")


def collect(repo, base, changed_files, ev, *, months=24):
    since = "{} months ago".format(months)
    scanned, seen = 0, set()
    for cf in changed_files:
        if cf.status == "A":
            continue
        for h in cf.hunks:
            if h.old_len == 0:
                continue
            end = h.old_start + h.old_len - 1
            # line_history는 (shape.py의 노이즈-워크와 마찬가지로) Commit이
            # 아니라 sha 문자열을 최신순으로 돌려준다 — commit_meta로 변환.
            for sha in gitq.line_history(repo, cf.old_path, h.old_start, end,
                                          since=since, rev=base):
                scanned += 1
                if sha in seen:
                    continue
                c = gitq.commit_meta(repo, sha)
                if not REVERT_SUBJECT_RE.search(c.subject):
                    continue
                seen.add(sha)
                m = REVERTS_BODY_RE.search(c.body)
                reverted = m.group(1) if m else ""
                cites = [Citation("commit", sha=c.sha)]
                # "This reverts commit <sha>"는 실제 `git revert`가 남긴
                # 본문일 때만 full sha(40자)를 준다 — 사람이 손으로 쓴
                # revert 커밋의 짧은/부정확한 언급까지 두 번째 인용으로
                # 끌어오면 존재하지 않는 커밋을 인용할 위험이 있다.
                if len(reverted) == 40:
                    cites.append(Citation("commit", sha=reverted))
                ev.add(Finding(
                    "precedent", "revert",
                    "{} was later reverted/hotfixed here: {} ({})".format(
                        cf.old_path, c.sha[:7], c.subject),
                    flag=True, citations=cites,
                    data={"revert_sha": c.sha, "reverted_sha": reverted,
                          "path": cf.old_path},
                ))
    ev.meta["precedent"] = {
        "commits_scanned": scanned,
        "reverts": len(seen),
        "window_months": months,
    }
