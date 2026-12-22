# PROGRESS — Tolerate missing macOS runners

Status: Merged (#54, 2026-12-19); every task done

[Product brief](PRD.md) · [Technical plan](TECH_PLAN.md)

## Contents

- [Milestones](#milestones)
- [Evidence ledger](#evidence-ledger)

## Milestones

- [x] M0-T01: `runner_availability.py` with `assess()` and the API reader.
- [x] M0-T02: Both macOS aggregate checks call it; the E2E manifest accepts
  excused macOS pairs.
- [x] M0-T03: Tests on recorded job shapes, the manifest and the routing.
- [x] M0-T04: [CI workflows: Missing macOS runners](../../architecture/CIWorkflows.md#missing-macos-runners),
  Cross-platform testing and Testing updated.

## Evidence ledger

| Milestone | Command | Platform | Result |
| --- | --- | --- | --- |
| M0 | `python3 -m unittest discover -s .github/ci/tests` | Linux | Passes; the two workflow-wiring tests fail against the previous workflows |
| M0 | `python3 -m unittest test_orchestration` in `tests/e2e` | Linux | Passes, the new manifest test included |
