import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent / "fixtures"))
sys.path.insert(0, str(Path(__file__).parent.parent / "skills" / "what-am-i-approving" / "scripts"))
import make_briefer_repo
import gitq
import noise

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
            # formatter 커밋은 breadth+키워드 경로로 N1 noise로 분류돼야 한다
            # (whitespace-only는 아니다: 게스트 분기 라인에 실제 토큰 수정이
            # 섞여 있어야 blame -w가 그 라인을 이 커밋으로 잡을 수 있다)
            meta = gitq.commit_meta(tmp, shas["formatter"])
            verdict = noise.score(
                meta,
                whitespace_only=gitq.is_whitespace_only(tmp, shas["formatter"]),
                paths=gitq.changed_paths(tmp, shas["formatter"]),
            )
            self.assertTrue(verdict.is_noise)
            self.assertEqual(verdict.category, "N1")
            # 게스트 분기 라인의 blame은 formatter를 가리켜야 한다 (noise
            # 워커가 실제로 이 커밋을 지나쳐야 하는 이유)
            main_auth = gitq.run_git(tmp, ["show", "main:src/auth.py"])
            guest_line_no = next(
                i for i, line in enumerate(main_auth.splitlines(), start=1)
                if "guest sessions" in line)
            blame = gitq.blame_shas(tmp, "src/auth.py", guest_line_no, guest_line_no, rev="main")
            self.assertIn(shas["formatter"], blame)
            # revert 커밋 본문에 reverted sha가 박혀 있어야 precedent가 파싱한다
            revert_meta = gitq.commit_meta(tmp, shas["revert"])
            self.assertIn(shas["tighten"][:7], revert_meta.body[:200] + revert_meta.body)


if __name__ == "__main__":
    unittest.main()
