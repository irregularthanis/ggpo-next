# PROGRESS — Evidence from the embedder contracts

Status: In review

[Product brief](PRD.md) · [Technical plan](TECH_PLAN.md)

## Contents

- [Milestones](#milestones)
- [Evidence ledger](#evidence-ledger)

## Milestones

- [x] M0-T01: The harness collects and prints evidence.
- [x] M0-T02: `embedder_contract_harness` tests.
- [x] M0-T03: Testing.md.
- [x] M0-T04: Carried up the stack (M1–M5 and the docs PR).

## Evidence ledger

| Milestone | Command | Platform | Result |
| --- | --- | --- | --- |
| M0 | `python3 test_embedder_contracts.py` in `tests/smoke` | Linux | 5 tests pass; all 5 fail against the previous harness |
