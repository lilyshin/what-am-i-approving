"""base...head diff를 구조화한다. 모든 git 호출은 gitq 가드 경유."""
import re
from dataclasses import dataclass, replace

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


def _file_lines_at(repo, rev, path):
    """`path`'s content at `rev`, split into lines, or None when it can't be
    read there (e.g. `path` doesn't exist at `rev` — a deleted file)."""
    try:
        content = gitq.run_git(repo, ["show", rev + ":" + path])
    except RuntimeError:
        return None
    return content.splitlines()


def _enclosing_symbol(file_lines, new_start):
    """Nearest def/class (at any indentation) above `new_start` (1-based,
    unified-diff new-file line number), scanning `file_lines` backward.

    Unlike git's own hunk-header funcname heuristic — which only matches a
    line starting at column 0 — this looks at every indentation level, so
    it correctly finds a method inside a class instead of stopping at the
    class line. None when `file_lines` is None (unreadable file) or no
    match is found above the position.

    Returns the matched `keyword name` text (e.g. `"def validate"`), not
    the bare name, so it stays in the same shape as git's raw header text
    and `changed_symbols` can extract the name from either source the
    same way.
    """
    if file_lines is None:
        return None
    for line in reversed(file_lines[:max(new_start - 1, 0)]):
        m = _SYMBOL_RE.search(line)
        if m:
            return m.group(0)
    return None


def diff_files(repo, base, head):
    ns = gitq.run_git(repo, ["-c", "core.quotepath=off", "diff", "-M",
                             "--name-status", base + "..." + head])
    out = []
    file_lines_cache = {}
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
        if path not in file_lines_cache:
            file_lines_cache[path] = _file_lines_at(repo, head, path)
        file_lines = file_lines_cache[path]
        hunks = []
        for h in _parse_hunks(raw):
            # Prefer the file-content-derived symbol: scanning at head
            # finds the nearest def/class at any indentation, so it is
            # always at least as specific as git's own header context
            # (which only matches column-0 lines and stops at, say, the
            # enclosing class instead of the changed method).
            enclosing = _enclosing_symbol(file_lines, h.new_start)
            hunks.append(replace(h, context=enclosing) if enclosing else h)
        out.append(ChangedFile(path=path, old_path=old_path, status=status,
                               hunks=tuple(hunks)))
    return out


def changed_symbols(changed_file):
    syms = set()
    for h in changed_file.hunks:
        for line in h.added + h.removed + (h.context,):
            m = _SYMBOL_RE.search(line)
            if m:
                syms.add(m.group(1))
    return syms
