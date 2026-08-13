import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent / "fixtures"))
sys.path.insert(0, str(Path(__file__).parent.parent / "skills" / "what-am-i-approving" / "scripts"))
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

    def test_noise_jump_resolves_to_line_owner_not_hunk_newest(self):
        # formatter가 가린 라인은 hotfix가 썼다. revert는 같은 hunk의 다른
        # 라인(3번)을 건드린 더 최신 커밋일 뿐이라, hunk 범위 전체를 훑으면
        # (base 기준) revert가 먼저 걸려 잘못 뽑힌다 — 워크를 blamed_sha
        # 시점으로 좁혀야 formatter가 가린 라인의 진짜 주인인 hotfix가 나온다.
        # collect()가 만드는 intro_shas 집합만으로는 이 버그를 못 잡는다
        # (hotfix는 4번 라인의 direct blame으로도 독립적으로 나오기 때문에,
        # formatter의 워크가 revert로 잘못 착지해도 hotfix는 여전히 집합에
        # 있다) — 그래서 _real_intro를 formatter sha로 직접 호출해 못박는다.
        cf = next(f for f in self.files if f.old_path == "src/auth.py")
        h = cf.hunks[0]
        start, end = h.old_start, h.old_start + h.old_len - 1
        resolved = shape._real_intro(
            self.repo, cf.old_path, start, end, self.shas["formatter"])
        self.assertEqual(resolved.sha, self.shas["hotfix"])
        self.assertNotEqual(resolved.sha, self.shas["revert"])

    def test_revert_still_legitimate_for_its_own_line(self):
        # revert는 3번 라인의 direct blame으로는 정당하게 나와야 한다 (자기
        # 자신이 노이즈가 아니므로 워크 없이 그대로 반환) — 위 테스트가
        # revert를 완전히 배제하는 방향으로 과잉 수정되지 않았는지 확인.
        cf = next(f for f in self.files if f.old_path == "src/auth.py")
        h = cf.hunks[0]
        start, end = h.old_start, h.old_start + h.old_len - 1
        resolved = shape._real_intro(
            self.repo, cf.old_path, start, end, self.shas["revert"])
        self.assertEqual(resolved.sha, self.shas["revert"])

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
