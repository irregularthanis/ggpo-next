# PROGRESS — Evidence from the embedder contracts

Status: Merged (#45, 2026-12-20); open: M0-T04

[Product brief](PRD.md) · [Technical plan](TECH_PLAN.md)

## Contents

- [Milestones](#milestones)
- [Evidence ledger](#evidence-ledger)

## Milestones

- [x] M0-T01: The harness collects and prints evidence.
- [x] M0-T02: `embedder_contract_harness` tests.
- [x] M0-T03: Testing.md.
- [ ] M0-T04: Carried up the stack (M1–M5 and the docs PR) when #45 merges
  or at the next stack sync; it merges cleanly into each, and the harness
  test passes on the merged M3 and docs branches.

## Evidence ledger

| Milestone | Command | Platform | Result |
| --- | --- | --- | --- |
| M0 | `python3 test_embedder_contracts.py` in `tests/smoke` | Linux | 5 tests pass; all 5 fail against the previous harness |
| M0 | `ctest -L embedder` (peer fixtures built with `-j2`) | Linux | 4/4 pass, the real contracts included |
| M0-T04 | The same test on M0 merged into `feat/embedder-graceful-close` and `docs/upstream-parity-notice` | Linux | Passes on both |
