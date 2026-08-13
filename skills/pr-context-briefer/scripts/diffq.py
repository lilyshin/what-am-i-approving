"""base...head diff를 구조화한다. 모든 git 호출은 gitq 가드 경유."""
import re
from dataclasses import dataclass

import gitq

_HUNK_RE = re.compile(r"^@@ -(\d+)(?:,(\d+))? \+(\d+)(?:,(\d+))? @@(.*)")
_SYMBOL_RE = re.compile(r"\b(?:def|class|fun|func|function|fn)\s+([A-Za-z_]\w*)")


@dataclass(frozen=True)
class Hunk:
    old_start: int
    old_len: int
    new_start: int
    new_len: int
    added: tuple
    removed: tuple
    context: str = ""


@dataclass(frozen=True)
class ChangedFile:
    path: str
    old_path: str
    status: str
    hunks: tuple


def _parse_hunks(raw):
    hunks, cur, added, removed, ctx = [], None, [], [], ""

    def flush():
        if cur is not None:
            hunks.append(Hunk(cur[0], cur[1], cur[2], cur[3],
                              tuple(added), tuple(removed), ctx))

    for line in raw.splitlines():
        m = _HUNK_RE.match(line)
        if m:
            flush()
            cur = (int(m.group(1)), int(m.group(2) or "1"),
                   int(m.group(3)), int(m.group(4) or "1"))
            added, removed, ctx = [], [], (m.group(5) or "").strip()
        elif cur is not None and line.startswith("+") and not line.startswith("+++"):
            added.append(line[1:])
        elif cur is not None and line.startswith("-") and not line.startswith("---"):
            removed.append(line[1:])
    flush()
    return tuple(hunks)


def diff_files(repo, base, head):
    ns = gitq.run_git(repo, ["-c", "core.quotepath=off", "diff", "-M",
                             "--name-status", base + "..." + head])
    out = []
    for line in ns.splitlines():
        parts = line.split("\t")
        code = parts[0]
        if code.startswith("R"):
            status, old_path, path = "R", parts[1], parts[2]
        else:
            status, old_path, path = code[0], parts[1], parts[1]
        raw = gitq.run_git(repo, ["-c", "core.quotepath=off", "diff", "-M",
                                  "--no-color", "--no-ext-diff", "--unified=0",
                                  base + "..." + head, "--", old_path, path])
        out.append(ChangedFile(path=path, old_path=old_path, status=status,
                               hunks=_parse_hunks(raw)))
    return out


def changed_symbols(changed_file):
    syms = set()
    for h in changed_file.hunks:
        for line in h.added + h.removed + (h.context,):
            m = _SYMBOL_RE.search(line)
            if m:
                syms.add(m.group(1))
    return syms
