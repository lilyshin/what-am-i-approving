import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent / "fixtures"))
sys.path.insert(0, str(Path(__file__).parent.parent / "skills" / "pr-context-briefer" / "scripts"))
import make_briefer_repo
import diffq

_TMP = tempfile.gettempdir()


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


if __name__ == "__main__":
    unittest.main()
