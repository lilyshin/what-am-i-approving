import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent / "fixtures"))
sys.path.insert(0, str(Path(__file__).parent.parent / "skills" / "pr-context-briefer" / "scripts"))
import make_briefer_repo
import diffq
import shape
from evidence import Evidence

_TMP = tempfile.gettempdir()


class TestShape(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory(dir=_TMP)
        self.repo = self._tmp.name
        self.shas = make_briefer_repo.build(self.repo)
        self.files = diffq.diff_files(self.repo, "main", "HEAD")

    def tearDown(self):
        self._tmp.cleanup()

    def test_intro_walks_past_formatter_to_hotfix(self):
        ev = Evidence()
        shape.collect(self.repo, "main", self.files, ev)
        intros = [f for f in ev.findings if f.kind == "intro"]
        intro_shas = {f.data["intro_sha"] for f in intros}
        # 포매터 커밋이 도입 커밋으로 지목되면 안 된다
        self.assertNotIn(self.shas["formatter"], intro_shas)
        # 게스트 분기 삭제 hunk의 진짜 도입 커밋은 hotfix
        self.assertIn(self.shas["hotfix"], intro_shas)

    def test_hotfix_intro_is_flagged_with_citations(self):
        ev = Evidence()
        shape.collect(self.repo, "main", self.files, ev)
        hot = next(f for f in ev.findings
                   if f.kind == "intro" and f.data["intro_sha"] == self.shas["hotfix"])
        self.assertTrue(hot.flag)
        self.assertTrue(any(c.kind == "commit" and c.sha == self.shas["hotfix"]
                            for c in hot.citations))
        self.assertIn("INC-42", hot.data["tickets"])

    def test_pure_addition_suppressed(self):
        ev = Evidence()
        shape.collect(self.repo, "main", self.files, ev)
        reasons = [s.reason for s in ev.suppressed if s.section == "shape"]
        self.assertIn("new file has no prior history", reasons)


if __name__ == "__main__":
    unittest.main()
