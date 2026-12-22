# PROGRESS — Full CI only for the stacked pull request next to merge

Status: Merged (#64, 2026-12-20); open: M0-T05

[Product brief](PRD.md) · [Technical plan](TECH_PLAN.md)

## Contents

- [Milestones](#milestones)
- [Evidence ledger](#evidence-ledger)

## Milestones

- [x] M0-T01: [`stack_scope.py`](../../../.github/ci/stack_scope.py) decides full or stacked.
- [x] M0-T02: The classifier asks it on pull requests; label read permission
  where the token is limited; label `ci-full` created.
- [x] M0-T03: [`test_stack_scope.py`](../../../.github/ci/tests/test_stack_scope.py) and a routing case.
- [x] M0-T04: [CI workflows: Stacked pull requests](../../architecture/CIWorkflows.md#stacked-pull-requests)
  and the Testing contract row.
- [ ] M0-T05: After merge, the next stack sync runs full CI on #45 only, and
  the pull request above #45 gets full CI once #45 merges.

## Evidence ledger

| Milestone | Command | Platform | Result |
| --- | --- | --- | --- |
| M0 | `python3 -m unittest discover -s .github/ci/tests` | Linux | 86 tests pass |
| M0 | `stack_scope.py --base-ref test/embedder-support-m0 --default-branch master --pr 47` against the live API | Linux | `stacked` |
| M0 | `stack_scope.py --base-ref master --default-branch master --pr 45` | Linux | `full` |
