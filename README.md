# pr-context-briefer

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

Design phase. See
[`docs/specs/2026-08-13-pr-context-briefer-design.md`](docs/specs/2026-08-13-pr-context-briefer-design.md).

## Planned usage

```
/brief 482            # brief me on PR #482 (gh CLI)
/brief <pr-url>       # same, by URL
/brief                # current branch vs its base, no GitHub needed
```

Output: a four-section markdown briefing in the terminal — intent
mismatches, why-shaped history, blast radius, precedent — where sections
with nothing noteworthy collapse to a single line.

## License

MIT
