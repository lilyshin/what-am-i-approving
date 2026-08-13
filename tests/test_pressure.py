import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent / "fixtures"))
sys.path.insert(0, str(Path(__file__).parent.parent / "skills" / "what-am-i-approving" / "scripts"))
import make_briefer_repo
import gather
import render

_TMP = tempfile.gettempdir()


def _git(root, *args):
    return subprocess.run(
        ["git", "-c", "user.name=t", "-c", "user.email=t@t", *args],
        cwd=root, check=True, capture_output=True, text=True).stdout


class TestEndToEnd(unittest.TestCase):
    def test_full_pipeline_local_mode(self):
        with tempfile.TemporaryDirectory(dir=_TMP) as tmp:
            make_briefer_repo.build(tmp)
            ev = gather.run(tmp)
            md = render.skeleton(ev, lang="ko")
            self.assertIn("## 의도", md)
            self.assertIn("## 배경", md)
            # 핫픽스 도입 커밋이 ⚠️와 인용을 달고 나온다
            flagged = [l for l in md.splitlines() if "⚠️" in l]
            self.assertTrue(flagged)
            self.assertEqual(render.check(md, ev), [])


class TestKoreanPaths(unittest.TestCase):
    def test_korean_path_survives_pipeline(self):
        with tempfile.TemporaryDirectory(dir=_TMP) as tmp:
            make_briefer_repo.build(tmp)
            # feature 브랜치 위에 한글 경로 파일 추가
            p = Path(tmp) / "src" / "한글모듈.py"
            p.write_text("def 한글함수():\n    return 1\n", encoding="utf-8")
            _git(tmp, "add", "-A")
            _git(tmp, "commit", "-m", "feat: add korean module")
            add_sha = _git(tmp, "rev-parse", "HEAD").strip()

            ev = gather.run(tmp)
            paths = [s.data.get("path", "") for s in ev.suppressed] + [
                f.data.get("path", "") for f in ev.findings]
            joined = " ".join(paths) + " " + ev.to_json()
            self.assertIn("한글모듈.py", joined)  # 이스케이프 없이 보존

            # 새 파일은 shape 관문에서 "이전 이력 없음"으로 걸러지므로 이걸로는
            # 아직 렌더 마크다운까지 경로가 도달하는지 증명이 안 된다. hunk가
            # 있는 수정으로 만들어 배경 섹션의 커밋 인용에 실제로 실리는지
            # 끝까지 확인한다 — git(quotepath=off) → diffq → shape → evidence
            # → to_json(ensure_ascii=False) → render.skeleton 전 구간.
            p.write_text("def 한글함수():\n    return 2  # 한글주석\n", encoding="utf-8")
            _git(tmp, "add", "-A")
            _git(tmp, "commit", "-m", "feat: tweak korean module")

            ev2 = gather.run(tmp, base=add_sha)
            md = render.skeleton(ev2, lang="ko")
            self.assertIn("한글모듈.py", md)  # 렌더된 마크다운에도 이스케이프 없이 보존
            self.assertEqual(render.check(md, ev2), [])


if __name__ == "__main__":
    unittest.main()
