"""[배경] PR이 건드리는 라인의 진짜 도입 커밋과 그 사연."""
import re

import gitq
import noise
from evidence import Citation, Finding

FIX_RE = re.compile(r"(?i)\b(fix|hotfix|bugfix|bug|incident|patch|revert)\b"
                    r"|핫픽스|장애|긴급|버그")
TICKET_RE = re.compile(r"\b[A-Z][A-Z0-9]{1,9}-\d+\b")


def _is_noise(repo, commit):
    return noise.score(
        commit,
        whitespace_only=gitq.is_whitespace_only(repo, commit.sha),
        paths=gitq.changed_paths(repo, commit.sha),
    ).is_noise


def _real_intro(repo, path, start, end, blamed_sha):
    commit = gitq.commit_meta(repo, blamed_sha)
    if not _is_noise(repo, commit):
        return commit
    # 노이즈 뒤의 진짜 도입 커밋: 그 라인 범위의 히스토리에서 첫 비노이즈.
    # line_history는 (Commit이 아니라) sha 문자열을 최신순으로 돌려준다.
    # rev는 base가 아니라 blamed_sha 자체로 건다: 노이즈 커밋보다 나중에
    # 나온 커밋은 그 노이즈가 가린 내용을 쓴 커밋일 수 없으므로, 워크를
    # 노이즈 커밋 시점까지의 히스토리로 좁혀야 같은 hunk 안 다른 라인의
    # 최신 커밋을 잘못 집어오는 일이 없다.
    for cand_sha in gitq.line_history(repo, path, start, end, rev=blamed_sha):
        if cand_sha == blamed_sha:
            continue
        cand = gitq.commit_meta(repo, cand_sha)
        if not _is_noise(repo, cand):
            return cand
    return commit  # 전부 노이즈면 원래 blame 결과를 그대로 (표시는 render 몫)


def collect(repo, base, changed_files, ev, *, max_range=400):
    seen = set()
    for cf in changed_files:
        if cf.status == "A":
            ev.suppress("shape", "new file has no prior history", path=cf.path)
            continue
        for h in cf.hunks:
            if h.old_len == 0:
                ev.suppress("shape", "pure addition", path=cf.old_path, line=h.old_start)
                continue
            start = h.old_start
            end = min(h.old_start + h.old_len - 1, h.old_start + max_range - 1)
            for sha in set(gitq.blame_shas(repo, cf.old_path, start, end, rev=base)):
                intro = _real_intro(repo, cf.old_path, start, end, sha)
                key = (cf.old_path, intro.sha)
                if key in seen:
                    continue
                seen.add(key)
                text = intro.subject + " " + intro.body
                flag = bool(FIX_RE.search(text))
                ev.add(Finding(
                    "shape", "intro",
                    "lines {}-{} of {} introduced by {} ({})".format(
                        start, end, cf.old_path, intro.sha[:7], intro.subject),
                    flag=flag,
                    citations=[Citation("commit", sha=intro.sha),
                               Citation("loc", path=cf.old_path, line=start)],
                    data={"intro_sha": intro.sha, "subject": intro.subject,
                          "tickets": sorted(set(TICKET_RE.findall(text)))},
                ))
