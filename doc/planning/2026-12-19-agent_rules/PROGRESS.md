# PROGRESS — Rules for agents

Status: In review

[Product brief](PRD.md) · [Technical plan](TECH_PLAN.md)

## Contents

- [Milestones](#milestones)
- [Evidence ledger](#evidence-ledger)

## Milestones

- [x] M0-T01: `AGENTS.md` with the four rules; `CLAUDE.md` imports it.
- [x] M0-T03: How to write a trio: diagrams whenever possible, referenced
  artifacts over prose, before/after code examples; this trio follows them.
- [x] M0-T02: `test_planning_trios.py` checks the trio structure and the
  rules file.

## Evidence ledger

| Milestone | Branch | Command | Platform | Result |
| --- | --- | --- | --- | --- |
| M0 | `docs/agent-rules` | `python3 -m unittest discover -s .github/ci/tests` | Linux | Passes; the contents check fails if a section of this trio is left out of its contents list |
