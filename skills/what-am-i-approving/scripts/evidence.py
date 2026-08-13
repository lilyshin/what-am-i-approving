"""증거 컨테이너: 수집기가 채우고, LLM이 읽고, render가 집행한다."""
import json
from dataclasses import dataclass, field, asdict

SECTIONS = ("intent", "shape", "radius", "precedent")


@dataclass(frozen=True)
class Citation:
    kind: str            # "commit" | "loc"
    sha: str = ""
    path: str = ""
    line: int = 0

    def label(self):
        if self.kind == "commit":
            return self.sha[:7]
        return "{}:{}".format(self.path, self.line)


@dataclass
class Finding:
    section: str
    kind: str
    summary: str
    flag: bool = False
    citations: list = field(default_factory=list)
    data: dict = field(default_factory=dict)


@dataclass
class Suppressed:
    section: str
    reason: str
    data: dict = field(default_factory=dict)


class Evidence:
    def __init__(self, meta=None):
        self.meta = meta or {}
        self.findings = []
        self.suppressed = []

    def add(self, finding):
        if finding.section not in SECTIONS:
            raise ValueError("unknown section: " + finding.section)
        if finding.flag and not finding.citations:
            raise ValueError("flagged finding requires citations: " + finding.summary)
        self.findings.append(finding)

    def suppress(self, section, reason, **data):
        self.suppressed.append(Suppressed(section, reason, data))

    def to_json(self):
        return json.dumps({
            "meta": self.meta,
            "findings": [asdict(f) for f in self.findings],
            "suppressed": [asdict(s) for s in self.suppressed],
        }, ensure_ascii=False, indent=2)

    @classmethod
    def from_json(cls, text):
        raw = json.loads(text)
        ev = cls(raw.get("meta", {}))
        for f in raw.get("findings", []):
            f = dict(f)
            f["citations"] = [Citation(**c) for c in f.get("citations", [])]
            ev.findings.append(Finding(**f))
        for s in raw.get("suppressed", []):
            ev.suppressed.append(Suppressed(**s))
        return ev

    def cited_labels(self):
        shas, locs = set(), set()
        for f in self.findings:
            for c in f.citations:
                if c.kind == "commit":
                    shas.add(c.sha)
                else:
                    locs.add("{}:{}".format(c.path, c.line))
        return shas, locs
