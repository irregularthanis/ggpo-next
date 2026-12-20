# PROGRESS — macOS excuse: unannotated cancellations and 502 job lists

Status: In review

[Product brief](PRD.md) · [Technical plan](TECH_PLAN.md)

## Contents

- [Milestones](#milestones)
- [Evidence ledger](#evidence-ledger)

## Milestones

- [x] M0-T01: Shrinking pages in `list_jobs`; `tested_merge.py` uses it.
- [x] M0-T02: Unannotated cancellations excused while the run is not cancelled; both aggregates pass `cancelled()`.
- [x] M0-T03: New cases in [`test_runner_availability.py`](../../../.github/ci/tests/test_runner_availability.py).
- [x] M0-T04: [CI workflows: Missing macOS runners](../../architecture/CIWorkflows.md#missing-macos-runners).
- [ ] M0-T05: Green on this pull request; #48's E2E passes on a re-run after merge.

## Evidence ledger

| Milestone | Command | Platform | Result |
| --- | --- | --- | --- |
| M0 | `python3 -m unittest discover -s .github/ci/tests` | Linux | 100 tests pass |
| M0 | `RUN_CANCELLED=false runner_availability.py --scope e2e` on run 50642617324 (live API) | Linux | 502 at 100 per page, then 50 works; 4 jobs excused, exit 0 |
| M0 | Same with `RUN_CANCELLED=true` | Linux | The 4 jobs reported as failures, exit 1 |
