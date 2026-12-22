# PROGRESS — Rules for agents

Status: Merged (#53, 2026-12-19); every task done

[Product brief](PRD.md) · [Technical plan](TECH_PLAN.md)

## Contents

- [Milestones](#milestones)
- [Evidence ledger](#evidence-ledger)

## Milestones

- [x] M0-T01: `AGENTS.md` with the four rules; `CLAUDE.md` imports it.
- [x] M0-T03: How to write a trio: diagrams whenever possible, referenced
  artifacts over prose, before/after code examples; this trio follows them.
- [x] M0-T04: Only the classifier, its test and `classify-changes.yml` run
  every area; the rest of `.github/ci/` runs no build.
- [x] M0-T05: `repository-rules.yml` runs `.github/ci/tests` on every pull
  request, documentation-only ones included.
- [x] M0-T02: `test_planning_trios.py` checks the trio structure and the
  rules file.

## Evidence ledger

| Milestone | Branch | Command | Platform | Result |
| --- | --- | --- | --- | --- |
| M0 | `docs/agent-rules` | `python3 -m unittest discover -s .github/ci/tests` | Linux | Passes; the contents check fails if a section of this trio is left out of its contents list |
| M0 | `docs/agent-rules` | Same, against the previous `affected_areas.py` and without `repository-rules.yml` | Linux | The new routing tests fail with the old rule, and the workflow test errors without the file |
