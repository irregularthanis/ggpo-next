# PROGRESS — E2E pairs wait 20 minutes for their partner

Status: Merged (#58, 2026-12-20); open: M0-T04

[Product brief](PRD.md) · [Technical plan](TECH_PLAN.md)

## Contents

- [Milestones](#milestones)
- [Evidence ledger](#evidence-ledger)

## Milestones

- [x] M0-T01: Non-macOS matrix waits 20 minutes; job timeout 30.
- [x] M0-T02: Matrix test.
- [x] M0-T03: CrossPlatformTesting.md.
- [ ] M0-T04: E2E matrix passes on CI.

## Evidence ledger

| Milestone | Command | Platform | Result |
| --- | --- | --- | --- |
| M0 | `python3 -m unittest discover -s .github/ci/tests` | Linux | Passes; the new test fails against the previous workflow |
| M0 | `python3 -m unittest test_rendezvous test_orchestration` in `tests/e2e` | Linux | Passes |
