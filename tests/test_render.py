import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent / "fixtures"))
sys.path.insert(0, str(Path(__file__).parent.parent / "skills" / "what-am-i-approving" / "scripts"))
import render
from evidence import Citation, Evidence, Finding

SHA = "c0ffee1" + "0" * 33
_SCRIPTS = str(Path(__file__).parent.parent / "skills" / "what-am-i-approving" / "scripts")
_TMP = tempfile.gettempdir()


def _sample_ev():
    ev = Evidence(meta={"mode": "local", "shallow": False, "coverage": "",
                        "precedent": {"commits_scanned": 5, "reverts": 0,
                                      "window_months": 24}})
    ev.add(Finding("shape", "intro", "guest branch from hotfix", flag=True,
                   citations=[Citation("commit", sha=SHA),
                              Citation("loc", path="src/auth.py", line=5)],
                   data={"intro_sha": SHA, "subject": "hotfix", "tickets": []}))
    ev.add(Finding("radius", "caller", "src/jobs.py:4 uses validate_token",
                   flag=True,
                   citations=[Citation("loc", path="src/jobs.py", line=4)],
                   data={"path": "src/jobs.py", "line": 4,
                         "symbol": "validate_token", "covered": False}))
    return ev


def _caller_finding(i, flag=True, covered=False):
    return Finding("radius", "caller", "src/many.py:{} uses sym".format(i),
                   flag=flag,
                   citations=[Citation("loc", path="src/many.py", line=i)],
                   data={"path": "src/many.py", "line": i, "covered": covered})


class TestSkeleton(unittest.TestCase):
    def test_sections_in_order_korean(self):
        md = render.skeleton(_sample_ev(), lang="ko")
        i_intent = md.index("## 의도")
        i_shape = md.index("## 배경")
        i_radius = md.index("## 영향 범위")
        i_prec = md.index("## 전례")
        self.assertTrue(i_intent < i_shape < i_radius < i_prec)

    def test_sections_in_order_english(self):
        ev = _sample_ev()
        md = render.skeleton(ev, lang="en")
        i_intent = md.index("## Intent")
        i_shape = md.index("## Background")
        i_radius = md.index("## Blast radius")
        i_prec = md.index("## Precedent")
        self.assertTrue(i_intent < i_shape < i_radius < i_prec)

    def test_empty_precedent_collapses_with_counts(self):
        md = render.skeleton(_sample_ev(), lang="ko")
        self.assertIn("전례 — 특이사항 없음", md)
        self.assertIn("revert 0건", md)

    def test_flagged_lines_carry_marker_and_citation(self):
        md = render.skeleton(_sample_ev(), lang="ko")
        flagged = [l for l in md.splitlines() if "⚠️" in l]
        self.assertTrue(flagged)
        for line in flagged:
            self.assertTrue(SHA[:7] in line or ":" in line)

    def test_empty_section_collapses_to_single_line(self):
        # intent 섹션에 findings가 전혀 없으면 "제목 — 특이사항 없음" 한 줄.
        ev = Evidence(meta={"precedent": {"commits_scanned": 0, "reverts": 0,
                                          "window_months": 24}})
        md = render.skeleton(ev, lang="ko")
        self.assertIn("## 의도 — 특이사항 없음", md)
        self.assertIn("## 배경 — 특이사항 없음", md)
        self.assertIn("## 영향 범위 — 특이사항 없음", md)

    def test_covered_caller_gets_checkmark(self):
        ev = Evidence(meta={"precedent": {}})
        ev.add(Finding("radius", "caller", "src/jobs.py:9 uses foo (modified in PR)",
                       flag=False,
                       citations=[Citation("loc", path="src/jobs.py", line=9)],
                       data={"path": "src/jobs.py", "line": 9, "covered": True}))
        md = render.skeleton(ev, lang="ko")
        covered_lines = [l for l in md.splitlines() if "✓" in l]
        self.assertTrue(covered_lines)

    def test_more_than_eight_flagged_callers_caps_display(self):
        ev = Evidence(meta={"precedent": {}})
        for i in range(9):
            ev.add(_caller_finding(i))
        md = render.skeleton(ev, lang="ko")
        shown = [l for l in md.splitlines() if "⚠️" in l]
        self.assertEqual(len(shown), 3)
        self.assertIn("외 6곳", md)

    def test_eight_flagged_callers_does_not_collapse(self):
        # 정확히 cap(8)이면 접지 않는다 — "초과"만 접힘 조건.
        ev = Evidence(meta={"precedent": {}})
        for i in range(8):
            ev.add(_caller_finding(i))
        md = render.skeleton(ev, lang="ko")
        shown = [l for l in md.splitlines() if "⚠️" in l]
        self.assertEqual(len(shown), 8)
        self.assertNotIn("외", md)

    def test_shallow_and_coverage_warnings_at_head(self):
        ev = Evidence(meta={"shallow": True, "coverage": "analyzed 60 of 90 files",
                            "precedent": {}})
        md = render.skeleton(ev, lang="ko")
        lines = md.splitlines()
        self.assertEqual(lines[0], "> analyzed 60 of 90 files")
        self.assertIn("shallow clone", lines[1])

    def test_korean_renders_unescaped(self):
        md = render.skeleton(_sample_ev(), lang="ko")
        self.assertNotIn("\\uc758", md)  # 이스케이프 안 됨
        self.assertIn("의도", md)


class TestCheck(unittest.TestCase):
    def test_uncited_warning_rejected(self):
        ev = _sample_ev()
        bad = "리뷰 브리핑\n⚠️ 이 변경은 위험해 보입니다\n"
        violations = render.check(bad, ev)
        self.assertEqual(len(violations), 1)
        self.assertEqual(violations[0][0], 2)

    def test_cited_warning_passes(self):
        ev = _sample_ev()
        good = "⚠️ 게스트 분기는 핫픽스 " + SHA[:7] + " 로 도입됨\n"
        self.assertEqual(render.check(good, ev), [])

    def test_loc_citation_passes(self):
        ev = _sample_ev()
        good = "⚠️ src/jobs.py:4 는 새 예외를 처리하지 않음\n"
        self.assertEqual(render.check(good, ev), [])

    def test_unrelated_colon_does_not_fake_a_citation(self):
        # "⚠️ note: ..." 처럼 콜론은 있지만 evidence의 실제 path:line이
        # 아닌 줄은 여전히 위반으로 잡혀야 한다 (오탐 방지 확인).
        ev = _sample_ev()
        bad = "⚠️ note: this looks risky but cites nothing real\n"
        violations = render.check(bad, ev)
        self.assertEqual(len(violations), 1)

    def test_wrong_path_line_does_not_pass(self):
        # evidence에 없는 path:line은 통과시키면 안 된다.
        ev = _sample_ev()
        bad = "⚠️ src/other.py:99 참고\n"
        violations = render.check(bad, ev)
        self.assertEqual(len(violations), 1)

    def test_short_sha_prefix_below_seven_chars_rejected(self):
        # 7자 미만 접두어는 우연히 매치될 위험이 있으므로 인용으로 인정하지 않는다.
        ev = _sample_ev()
        bad = "⚠️ " + SHA[:6] + " 커밋 참고\n"
        violations = render.check(bad, ev)
        self.assertEqual(len(violations), 1)

    def test_multiple_violations_report_all_linenos(self):
        ev = _sample_ev()
        bad = "⚠️ 위험1\n정상 줄\n⚠️ 위험2\n"
        violations = render.check(bad, ev)
        self.assertEqual([v[0] for v in violations], [1, 3])


class TestEndToEnd(unittest.TestCase):
    """실제 gather.py 산출 evidence.json에 대해 skeleton/check CLI를 검증."""

    def setUp(self):
        import make_briefer_repo
        self._tmp = tempfile.TemporaryDirectory(dir=_TMP)
        self.repo = self._tmp.name
        make_briefer_repo.build(self.repo)
        self.evidence_path = Path(self.repo) / "evidence.json"
        subprocess.run(
            [sys.executable, "gather.py", "--repo", self.repo,
             "--out", str(self.evidence_path)],
            cwd=_SCRIPTS, check=True, capture_output=True, text=True)

    def tearDown(self):
        self._tmp.cleanup()

    def test_skeleton_cli_runs_on_real_evidence(self):
        proc = subprocess.run(
            [sys.executable, "render.py", "skeleton", str(self.evidence_path)],
            cwd=_SCRIPTS, capture_output=True, text=True)
        self.assertEqual(proc.returncode, 0, proc.stderr)
        self.assertIn("## 의도", proc.stdout)
        self.assertIn("## 배경", proc.stdout)
        self.assertIn("## 영향 범위", proc.stdout)
        self.assertIn("## 전례", proc.stdout)

    def test_check_cli_ok_on_skeleton_of_its_own_evidence(self):
        # skeleton이 만든 ⚠️ 줄은 그 evidence 자체의 인용을 쓰므로 check가
        # 통과해야 한다 (skeleton과 check가 같은 인용 규칙을 공유한다는 확인).
        skel = subprocess.run(
            [sys.executable, "render.py", "skeleton", str(self.evidence_path)],
            cwd=_SCRIPTS, capture_output=True, text=True, check=True).stdout
        briefing_path = Path(self.repo) / "briefing.md"
        briefing_path.write_text(skel, encoding="utf-8")
        proc = subprocess.run(
            [sys.executable, "render.py", "check", str(briefing_path),
             str(self.evidence_path)],
            cwd=_SCRIPTS, capture_output=True, text=True)
        self.assertEqual(proc.returncode, 0, proc.stdout + proc.stderr)
        self.assertIn("OK", proc.stdout)

    def test_check_cli_fails_on_fabricated_warning(self):
        briefing_path = Path(self.repo) / "bad_briefing.md"
        briefing_path.write_text("⚠️ 이건 근거 없는 주장입니다\n", encoding="utf-8")
        proc = subprocess.run(
            [sys.executable, "render.py", "check", str(briefing_path),
             str(self.evidence_path)],
            cwd=_SCRIPTS, capture_output=True, text=True)
        self.assertEqual(proc.returncode, 1)
        self.assertIn("line 1", proc.stdout)


if __name__ == "__main__":
    unittest.main()
