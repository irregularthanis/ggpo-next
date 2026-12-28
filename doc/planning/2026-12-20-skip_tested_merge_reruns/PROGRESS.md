# PROGRESS — Skip master runs that repeat a tested merge

Status: Merged (#62, 2026-12-20); open: M0-T05

[Product brief](PRD.md) · [Technical plan](TECH_PLAN.md)

## Contents

- [Milestones](#milestones)
- [Evidence ledger](#evidence-ledger)

## Milestones

- [x] M0-T01: [`tested_merge.py`](../../../.github/ci/tested_merge.py) decides from the
  merge commit, the tree record and the pull-request run's jobs.
- [x] M0-T02: [`classify-changes.yml`](../../../.github/workflows/classify-changes.yml)
  records the tested tree on pull requests and asks the script on `master`
  pushes; seven testing workflows opt in; NAT traversal grants `actions: read`.
- [x] M0-T03: [`test_tested_merge.py`](../../../.github/ci/tests/test_tested_merge.py) and
  a routing case in `test_affected_areas.py`.
- [x] M0-T04: [CI workflows: Master runs after a tested merge](../../architecture/CIWorkflows.md#master-runs-after-a-tested-merge)
  and the Testing contract row.
- [ ] M0-T05: The first `master` push after an up-to-date merge skips the
  seven workflows, and a push after an out-of-date merge runs them.

## Evidence ledger

| Milestone | Command | Platform | Result |
| --- | --- | --- | --- |
| M0 | `python3 -m unittest discover -s .github/ci/tests` | Linux | 72 tests pass |
| M0 | `tested_merge.py --sha d9b09e0` against the live API | Linux | `false`: no record for tree `625204eb` (pull requests before this change record none) |
| M0 | `already_tested` on #61's real Linux, macOS and E2E pull-request runs | Linux | Each qualifies: path, event, repository, head and all jobs `success` |
