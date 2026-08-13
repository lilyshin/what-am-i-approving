import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent / "fixtures"))
sys.path.insert(0, str(Path(__file__).parent.parent / "skills" / "what-am-i-approving" / "scripts"))
import make_briefer_repo
import diffq

_TMP = tempfile.gettempdir()

_CLASS_V1 = (
    "class TokenService:\n"
    "    def validate(self, token):\n"
    "        if token is None:\n"
    "            raise ValueError('token required')\n"
    "        return True\n"
)
_CLASS_V2 = _CLASS_V1.replace(
    "raise ValueError('token required')", "raise ValueError('token missing')")


def _git(root, *args):
    return subprocess.run(
        ["git", "-c", "user.name=fixture", "-c", "user.email=f@x.test",
         "-c", "commit.gpgsign=false", *args],
        cwd=root, check=True, capture_output=True, text=True).stdout


def _write(root, rel, content):
    with open(root + "/" + rel, "w", encoding="utf-8") as f:
        f.write(content)


def _commit(root, msg):
    _git(root, "add", "-A")
    _git(root, "commit", "-m", msg)


def _build_class_method_repo(root):
    """A class with one method; a follow-up commit edits only a line
    inside the method body. No .gitattributes, so git falls back to its
    generic column-0-only funcname heuristic for the hunk header, which
    would misreport the enclosing symbol as the class."""
    _git(root, "init", "-b", "main")
    _write(root, "service.py", _CLASS_V1)
    _commit(root, "feat: add TokenService")
    _write(root, "service.py", _CLASS_V2)
    _commit(root, "fix: tighten token error message")


class TestDiffq(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory(dir=_TMP)
        self.repo = self._tmp.name
        self.shas = make_briefer_repo.build(self.repo)

    def tearDown(self):
        self._tmp.cleanup()

    def test_diff_files_lists_feature_changes(self):
        files = diffq.diff_files(self.repo, "main", "HEAD")
        by_path = {f.path: f for f in files}
        self.assertIn("src/auth.py", by_path)
        self.assertIn("config/redis.yml", by_path)
        self.assertEqual(by_path["config/redis.yml"].status, "A")
        self.assertEqual(by_path["src/auth.py"].status, "M")
        auth = by_path["src/auth.py"]
        # 게스트 분기 제거 hunk가 removed 줄을 가진다
        removed = [l for h in auth.hunks for l in h.removed]
        self.assertTrue(any("guest sessions" in l for l in removed))

    def test_changed_symbols(self):
        files = diffq.diff_files(self.repo, "main", "HEAD")
        auth = next(f for f in files if f.path == "src/auth.py")
        self.assertIn("validate_token", diffq.changed_symbols(auth))


class TestEnclosingSymbol(unittest.TestCase):
    """Pins the defect: a one-line edit inside a class method must resolve
    to the method, not the enclosing class. Git's own hunk-header funcname
    heuristic only matches column-0 lines, so without a file-content-
    derived fallback it reports the class (`TokenService`) instead of the
    method (`validate`) — a wrong-but-non-empty symbol that would send a
    caller search hunting for callers of the class."""

    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory(dir=_TMP)
        self.repo = self._tmp.name
        _build_class_method_repo(self.repo)

    def tearDown(self):
        self._tmp.cleanup()

    def test_changed_symbols_returns_method_not_class(self):
        files = diffq.diff_files(self.repo, "HEAD~1", "HEAD")
        svc = next(f for f in files if f.path == "service.py")
        symbols = diffq.changed_symbols(svc)
        self.assertIn("validate", symbols)
        self.assertNotEqual(symbols, {"TokenService"})


if __name__ == "__main__":
    unittest.main()
