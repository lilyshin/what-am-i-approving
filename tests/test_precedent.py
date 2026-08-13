import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent / "fixtures"))
sys.path.insert(0, str(Path(__file__).parent.parent / "skills" / "what-am-i-approving" / "scripts"))
import make_briefer_repo
import diffq
import precedent
from evidence import Evidence
from diffq import ChangedFile, Hunk

_TMP = tempfile.gettempdir()


class TestPrecedent(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory(dir=_TMP)
        self.repo = self._tmp.name
        self.shas = make_briefer_repo.build(self.repo)
        self.files = diffq.diff_files(self.repo, "main", "HEAD")

    def tearDown(self):
        self._tmp.cleanup()

    def test_revert_in_touched_range_found(self):
        ev = Evidence()
        precedent.collect(self.repo, "main", self.files, ev)
        reverts = [f for f in ev.findings if f.kind == "revert"]
        self.assertTrue(any(f.data["revert_sha"] == self.shas["revert"]
                            for f in reverts))
        hit = next(f for f in reverts if f.data["revert_sha"] == self.shas["revert"])
        self.assertEqual(hit.data["reverted_sha"], self.shas["tighten"])
        self.assertTrue(hit.flag)

    def test_non_overlapping_range_is_not_a_precedent(self):
        # src/auth.py line 1 (the `def validate_token(...)` signature) was
        # introduced by shas["intro"] and never touched by the
        # tighten/revert pair (lines 3-5). A hunk over line 1 must not
        # surface the revert: matching is per touched line range, not
        # "this file had a revert somewhere in its history."
        cf = ChangedFile(path="src/auth.py", old_path="src/auth.py", status="M",
                          hunks=(Hunk(old_start=1, old_len=1, new_start=1,
                                      new_len=1, added=(), removed=()),))
        ev = Evidence()
        precedent.collect(self.repo, "main", [cf], ev)
        self.assertEqual([f for f in ev.findings if f.kind == "revert"], [])

    def test_meta_counts_recorded(self):
        ev = Evidence()
        precedent.collect(self.repo, "main", self.files, ev)
        self.assertGreaterEqual(ev.meta["precedent"]["commits_scanned"], 1)
        self.assertGreaterEqual(ev.meta["precedent"]["reverts"], 1)
        self.assertEqual(ev.meta["precedent"]["window_months"], 24)


if __name__ == "__main__":
    unittest.main()
