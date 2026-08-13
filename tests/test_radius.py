import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent / "fixtures"))
sys.path.insert(0, str(Path(__file__).parent.parent / "skills" / "what-am-i-approving" / "scripts"))
import make_briefer_repo
import diffq
import radius
from evidence import Evidence

_TMP = tempfile.gettempdir()


def _git(root, *args):
    return subprocess.run(
        ["git", "-c", "user.name=fixture", "-c", "user.email=f@x.test",
         "-c", "commit.gpgsign=false", *args],
        cwd=root, check=True, capture_output=True, text=True).stdout


def _write(root, rel, content):
    path = root + "/" + rel
    subprocess.run(["mkdir", "-p", path.rsplit("/", 1)[0]], check=True)
    with open(path, "w", encoding="utf-8") as f:
        f.write(content)


def _commit(root, msg):
    _git(root, "add", "-A")
    _git(root, "commit", "-m", msg)


class TestRadius(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory(dir=_TMP)
        self.repo = self._tmp.name
        make_briefer_repo.build(self.repo)
        self.files = diffq.diff_files(self.repo, "main", "HEAD")
        self.symbols = set()
        for f in self.files:
            self.symbols |= diffq.changed_symbols(f)

    def tearDown(self):
        self._tmp.cleanup()

    def test_unmodified_caller_flagged(self):
        ev = Evidence()
        radius.collect(self.repo, "HEAD", self.files, self.symbols, ev)
        callers = [f for f in ev.findings if f.kind == "caller"]
        jobs = [f for f in callers if f.data["path"] == "src/jobs.py"]
        self.assertEqual(len(jobs), 1)
        self.assertTrue(jobs[0].flag)
        self.assertFalse(jobs[0].data["covered"])

    def test_test_caller_suppressed(self):
        ev = Evidence()
        radius.collect(self.repo, "HEAD", self.files, self.symbols, ev)
        supp = [s for s in ev.suppressed if s.section == "radius"]
        self.assertTrue(any(s.data.get("path") == "tests/test_auth.py"
                            and s.reason == "test file caller" for s in supp))

    def test_definition_site_not_reported(self):
        ev = Evidence()
        radius.collect(self.repo, "HEAD", self.files, self.symbols, ev)
        callers = [f for f in ev.findings if f.kind == "caller"]
        # 정의부(src/auth.py의 def 라인)는 호출부가 아니다
        self.assertFalse(any(f.data["path"] == "src/auth.py" and
                             f.data.get("definition") for f in callers))


class TestRadiusCallSiteGuards(unittest.TestCase):
    """make_briefer_repo만으로는 재현되지 않는 경계 상황들:
    hard_cap 초과, 부분 문자열 오매치, 그리고 PR이 호출부 자체를 함께
    건드려 covered=True가 되는 경우. 각각 최소 합성 레포로 재현한다.
    """

    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory(dir=_TMP)
        self.repo = self._tmp.name

    def tearDown(self):
        self._tmp.cleanup()

    def _collect(self, hard_cap=50):
        files = diffq.diff_files(self.repo, "main", "HEAD")
        symbols = set()
        for f in files:
            symbols |= diffq.changed_symbols(f)
        ev = Evidence()
        radius.collect(self.repo, "HEAD", files, symbols, ev, hard_cap=hard_cap)
        return ev

    def test_over_cap_callers_suppressed(self):
        _git(self.repo, "init", "-b", "main")
        _write(self.repo, "src/lib.py", "def helper():\n    return 1\n")
        for i in range(3):
            _write(self.repo, "src/caller_{:02d}.py".format(i),
                   "from lib import helper\n\n\ndef use():\n    return helper()\n")
        _commit(self.repo, "feat: add helper and callers")
        _git(self.repo, "checkout", "-b", "feature/change")
        _write(self.repo, "src/lib.py", "def helper():\n    return 2\n")
        _commit(self.repo, "feat: change helper result")

        ev = self._collect(hard_cap=1)
        callers = [f for f in ev.findings if f.kind == "caller" and f.flag]
        over_cap = [s for s in ev.suppressed if s.reason == "over cap"]
        self.assertEqual(len(callers), 1)
        self.assertEqual(len(over_cap), 2)

    def test_substring_named_function_not_flagged(self):
        # "helper" 심볼을 grep --fixed-strings로 찾으면 "helper_v2"를 쓰는
        # 줄도 부분 문자열로 걸린다. 실제로 걸리지 않아야 한다.
        _git(self.repo, "init", "-b", "main")
        _write(self.repo, "src/lib.py",
               "def helper():\n    return 1\n\n\n"
               "def helper_v2():\n    return 2\n")
        _write(self.repo, "src/other.py",
               "from lib import helper_v2\n\n\n"
               "def run():\n    return helper_v2()\n")
        _commit(self.repo, "feat: add helper and helper_v2")
        _git(self.repo, "checkout", "-b", "feature/change")
        _write(self.repo, "src/lib.py",
               "def helper():\n    return 3\n\n\n"
               "def helper_v2():\n    return 2\n")
        _commit(self.repo, "feat: change helper result")

        ev = self._collect()
        callers = [f for f in ev.findings if f.kind == "caller"]
        self.assertFalse(any(f.data["path"] == "src/other.py" for f in callers))

    def test_caller_touched_by_pr_is_covered(self):
        _git(self.repo, "init", "-b", "main")
        _write(self.repo, "src/lib.py", "def helper():\n    return 1\n")
        _write(self.repo, "src/caller.py",
               "from lib import helper\n\n\ndef use():\n    return helper()\n")
        _commit(self.repo, "feat: add helper and caller")
        _git(self.repo, "checkout", "-b", "feature/change")
        _write(self.repo, "src/lib.py", "def helper():\n    return 2\n")
        _write(self.repo, "src/caller.py",
               "from lib import helper\n\n\ndef use():\n"
               "    # updated for review\n    return helper()\n")
        _commit(self.repo, "feat: change helper result and touch caller")

        ev = self._collect()
        callers = [f for f in ev.findings
                   if f.kind == "caller" and f.data["path"] == "src/caller.py"]
        self.assertEqual(len(callers), 1)
        self.assertFalse(callers[0].flag)
        self.assertTrue(callers[0].data["covered"])


if __name__ == "__main__":
    unittest.main()
