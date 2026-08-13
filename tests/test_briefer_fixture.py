import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent / "fixtures"))
sys.path.insert(0, str(Path(__file__).parent.parent / "skills" / "pr-context-briefer" / "scripts"))
import make_briefer_repo
import gitq

_TMP = tempfile.gettempdir()


class TestBrieferFixture(unittest.TestCase):
    def test_build_shape(self):
        with tempfile.TemporaryDirectory(dir=_TMP) as tmp:
            shas = make_briefer_repo.build(tmp)
            for key in ("intro", "hotfix", "formatter", "tighten", "revert", "feat1", "mixin"):
                self.assertIn(key, shas)
                self.assertEqual(len(shas[key]), 40)
            branch = gitq.run_git(tmp, ["rev-parse", "--abbrev-ref", "HEAD"]).strip()
            self.assertEqual(branch, "feature/WORKMSG-1204-workspace-check")
            # formatter 커밋은 whitespace-only여야 noise N1로 분류된다
            self.assertTrue(gitq.is_whitespace_only(tmp, shas["formatter"]))
            # revert 커밋 본문에 reverted sha가 박혀 있어야 precedent가 파싱한다
            meta = gitq.commit_meta(tmp, shas["revert"])
            self.assertIn(shas["tighten"][:7], meta.body[:200] + meta.body)


if __name__ == "__main__":
    unittest.main()
