"""evidence.json → 마크다운 스켈레톤 + 브리핑 인용 집행."""
import argparse
import sys

from evidence import SECTIONS, Evidence

_L = {
    "ko": {"intent": "의도", "shape": "배경", "radius": "영향 범위",
           "precedent": "전례",
           "none": "특이사항 없음",
           "prec_none": "전례 — 특이사항 없음 ({m}개월 내 {n}개 커밋 스캔, revert {r}건)",
           "more": "... 외 {n}곳 (--save 파일에 전체)",
           "shallow": "주의: shallow clone — 히스토리 섹션이 제한됨 (git fetch --unshallow 권장)"},
    "en": {"intent": "Intent", "shape": "Background", "radius": "Blast radius",
           "precedent": "Precedent",
           "none": "nothing noteworthy",
           "prec_none": "Precedent — nothing noteworthy ({n} commits scanned in {m} months, {r} reverts)",
           "more": "... and {n} more (full list with --save)",
           "shallow": "note: shallow clone — history sections are limited (consider git fetch --unshallow)"},
}
_CALLER_DISPLAY_CAP = 8
_CALLER_SHOWN = 3


def _line(f):
    marker = "⚠️ " if f.flag else ("✓ " if f.data.get("covered") else "- ")
    cites = " ".join("`" + c.label() + "`" for c in f.citations)
    return "{}{} {}".format(marker, f.summary, cites).rstrip()


def skeleton(ev, lang="ko"):
    t = _L[lang]
    out = []
    if ev.meta.get("coverage"):
        out.append("> " + ev.meta["coverage"])
    if ev.meta.get("shallow"):
        out.append("> " + t["shallow"])
    for section in SECTIONS:
        found = [f for f in ev.findings if f.section == section]
        title = t[section]
        if section == "precedent" and not found:
            p = ev.meta.get("precedent", {})
            out.append("## " + t["prec_none"].format(
                m=p.get("window_months", "?"), n=p.get("commits_scanned", 0),
                r=p.get("reverts", 0)))
            continue
        if not found:
            out.append("## {} — {}".format(title, t["none"]))
            continue
        out.append("## " + title)
        if section == "radius":
            flagged = [f for f in found if f.flag]
            covered = [f for f in found if not f.flag]
            if len(flagged) > _CALLER_DISPLAY_CAP:
                for f in flagged[:_CALLER_SHOWN]:
                    out.append(_line(f))
                out.append(t["more"].format(n=len(flagged) - _CALLER_SHOWN))
            else:
                out.extend(_line(f) for f in flagged)
            out.extend(_line(f) for f in covered)
            continue
        if section == "intent":
            # intent_data는 원재료 — 스켈레톤엔 티켓·파일 수만 요약
            for f in found:
                d = f.data
                out.append("- branch `{}` tickets {} files {}".format(
                    d.get("branch", "?"), d.get("tickets", []),
                    len(d.get("changed_files", []))))
            continue
        out.extend(_line(f) for f in found)
    return "\n".join(out) + "\n"


def check(briefing_text, ev):
    shas, locs = ev.cited_labels()
    prefixes = {s[:7] for s in shas}
    violations = []
    for i, line in enumerate(briefing_text.splitlines(), 1):
        if "⚠️" not in line:
            continue
        ok = any(p in line for p in prefixes) or any(l in line for l in locs)
        if not ok:
            violations.append((i, line.strip()))
    return violations


def main(argv=None):
    ap = argparse.ArgumentParser()
    sub = ap.add_subparsers(dest="cmd", required=True)
    sk = sub.add_parser("skeleton")
    sk.add_argument("evidence")
    sk.add_argument("--lang", default="ko", choices=["ko", "en"])
    ck = sub.add_parser("check")
    ck.add_argument("briefing")
    ck.add_argument("evidence")
    args = ap.parse_args(argv)
    with open(args.evidence, encoding="utf-8") as f:
        ev = Evidence.from_json(f.read())
    if args.cmd == "skeleton":
        sys.stdout.write(skeleton(ev, lang=args.lang))
        return 0
    with open(args.briefing, encoding="utf-8") as f:
        text = f.read()
    violations = check(text, ev)
    if not violations:
        print("OK")
        return 0
    for lineno, line in violations:
        print("uncited warning at line {}: {}".format(lineno, line))
    return 1


if __name__ == "__main__":
    sys.exit(main())
