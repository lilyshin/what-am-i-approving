import json
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent / "fixtures"))
sys.path.insert(0, str(Path(__file__).parent.parent / "skills" / "what-am-i-approving" / "scripts"))
import make_briefer_repo
import gather
from evidence import Evidence

_TMP = tempfile.gettempdir()


class TestGather(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory(dir=_TMP)
        self.repo = self._tmp.name
        self.shas = make_briefer_repo.build(self.repo)

    def tearDown(self):
        self._tmp.cleanup()

    def test_local_end_to_end(self):
        ev = gather.run(self.repo)
        self.assertEqual(ev.meta["mode"], "local")
        self.assertFalse(ev.meta["shallow"])
        sections = {f.section for f in ev.findings}
        # 4개 섹션 모두 재료가 나와야 한다 (fixture가 그렇게 설계됨)
        self.assertEqual(sections, {"intent", "shape", "radius", "precedent"})

    def test_evidence_json_written(self):
        out = Path(self.repo) / "evidence.json"
        gather.main(["--repo", self.repo, "--out", str(out)])
        data = json.loads(out.read_text())
        self.assertIn("findings", data)
        self.assertIn("meta", data)

    def test_resolve_base_falls_back_to_main(self):
        base = gather.resolve_base(self.repo)
        # merge-base(main, HEAD) == main의 tip (feature는 main에서 분기)
        import gitq
        expected = gitq.run_git(self.repo, ["rev-parse", "main"]).strip()
        self.assertEqual(base, expected)


if __name__ == "__main__":
    unittest.main()
