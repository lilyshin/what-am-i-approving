import json
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent / "fixtures"))
sys.path.insert(0, str(Path(__file__).parent.parent / "skills" / "what-am-i-approving" / "scripts"))
import make_briefer_repo
import diffq
import intent
from evidence import Evidence

_TMP = tempfile.gettempdir()
_GH_FIXTURE = Path(__file__).parent / "fixtures" / "gh_pr_view.json"


class TestIntent(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory(dir=_TMP)
        self.repo = self._tmp.name
        make_briefer_repo.build(self.repo)
        self.files = diffq.diff_files(self.repo, "main", "HEAD")

    def tearDown(self):
        self._tmp.cleanup()

    def test_local_mode_collects_tickets_and_files(self):
        ev = Evidence()
        intent.collect(self.repo, "main", "HEAD", self.files, ev)
        f = next(x for x in ev.findings if x.kind == "intent_data")
        self.assertIn("WORKMSG-1204", f.data["tickets"])
        self.assertIn("config/redis.yml", f.data["changed_files"])
        self.assertEqual(f.data["pr_title"], "")

    def test_gh_mode_merges_pr_metadata(self):
        ev = Evidence()
        gh_pr = json.loads(_GH_FIXTURE.read_text())
        intent.collect(self.repo, "main", "HEAD", self.files, ev, gh_pr=gh_pr)
        f = next(x for x in ev.findings if x.kind == "intent_data")
        self.assertEqual(f.data["pr_title"], "Reject sessions without workspace")
        self.assertEqual(f.data["linked_issues"], [1204])


if __name__ == "__main__":
    unittest.main()
