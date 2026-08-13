import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent.parent / "skills" / "what-am-i-approving" / "scripts"))
from evidence import Citation, Finding, Evidence


class TestEvidence(unittest.TestCase):
    def test_flagged_finding_requires_citation(self):
        ev = Evidence()
        with self.assertRaises(ValueError):
            ev.add(Finding("shape", "intro", "no evidence", flag=True))

    def test_unknown_section_rejected(self):
        ev = Evidence()
        with self.assertRaises(ValueError):
            ev.add(Finding("misc", "x", "s"))

    def test_json_roundtrip(self):
        ev = Evidence(meta={"mode": "local"})
        c = Citation("commit", sha="a" * 40)
        loc = Citation("loc", path="src/한글경로.py", line=12)
        ev.add(Finding("shape", "intro", "intro found", flag=True,
                       citations=[c, loc], data={"ticket": "INC-42"}))
        ev.suppress("radius", "test file caller", path="tests/test_x.py")
        back = Evidence.from_json(ev.to_json())
        self.assertEqual(back.meta["mode"], "local")
        self.assertEqual(len(back.findings), 1)
        f = back.findings[0]
        self.assertTrue(f.flag)
        self.assertEqual(f.citations[0].label(), "a" * 7)
        self.assertEqual(f.citations[1].label(), "src/한글경로.py:12")
        self.assertEqual(back.suppressed[0].reason, "test file caller")

    def test_cited_labels(self):
        ev = Evidence()
        ev.add(Finding("precedent", "revert", "s", flag=True,
                       citations=[Citation("commit", sha="b" * 40),
                                  Citation("loc", path="a.py", line=3)]))
        shas, locs = ev.cited_labels()
        self.assertIn("b" * 40, shas)
        self.assertIn("a.py:3", locs)


if __name__ == "__main__":
    unittest.main()
