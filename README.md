# what-am-i-approving

**It doesn't review the PR. It briefs the reviewer.**

Auto-reviewers hand you a list of complaints. This plugin hands you the
context you can't see in the diff — so *you* can press approve with
confidence:

- **Why is that code shaped that way?** The odd branch the PR deletes was
  a 2024 incident hotfix — here's the commit and the linked issue.
- **What does this change actually touch?** The author fixed two call
  sites; a third one they missed is now exposed to the new exception.
- **Has this gone wrong before?** A similar change to the same lines was
  reverted nine months ago.

Every claim carries a commit hash or `file:line` citation. No verdicts,
no severity scores — facts, so the human stays the reviewer.

Sibling of [can-i-delete-this](https://github.com/lilyshin/can-i-delete-this):
the same evidence-based git archaeology (formatter-noise filtering, rename
tracing, citation enforcement), pointed at pull requests.

## Status

Implemented. Read-only git layer, noise filter, four evidence collectors,
citation-enforced rendering, and the `/brief` command all exist and are
covered by an end-to-end test suite. See
[`docs/specs/2026-08-13-what-am-i-approving-design.md`](docs/specs/2026-08-13-what-am-i-approving-design.md)
for the design and
[`skills/what-am-i-approving/evidence-schema.md`](skills/what-am-i-approving/evidence-schema.md)
for the evidence format.

## Usage

```
/brief 482            # brief me on PR #482 (gh CLI)
/brief <pr-url>       # same, by URL
/brief                # current branch vs its base, no GitHub needed
/brief --save         # also write the briefing to briefing-<pr-or-branch>.md
```

A deterministic script gathers evidence (`gather.py` walks the repo with
git commands only — it never writes to it); the four sections are then
composed and every claim is mechanically checked for a citation before
it's shown:

- **Intent** — where the diff strays from what the branch/PR/tickets say
  it's doing. Only mismatches; it never restates the PR description.
- **Background** — the real commit that introduced the lines this PR
  touches, with formatter/rename noise filtered out so a "reformat"
  commit never gets credited for a hotfix it merely reindented.
- **Blast radius** — every call site of a changed symbol, PR-touched ones
  collapsed to a checkmark, untouched ones flagged if they're exposed to
  the new behavior.
- **Precedent** — past PRs that touched the same lines/symbols and were
  later reverted or hotfixed (24-month window by default).

Sections with nothing noteworthy collapse to a single line. Every ⚠️
carries a commit hash or `file:line` citation — the renderer refuses to
emit one that doesn't. This tool never issues a verdict; it hands the
human reviewer facts so they can approve with confidence.

## License

MIT
