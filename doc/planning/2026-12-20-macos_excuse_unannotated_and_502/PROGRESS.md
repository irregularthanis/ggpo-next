# PROGRESS — macOS excuse: unannotated cancellations and 502 job lists

Status: #68 and #70 merged

[Product brief](PRD.md) · [Technical plan](TECH_PLAN.md)

## Contents

- [Milestones](#milestones)
- [Evidence ledger](#evidence-ledger)

## Milestones

- [x] M0-T01: Shrinking pages in `list_jobs`; `tested_merge.py` uses it.
- [x] M0-T02: Unannotated cancellations excused while the run is not cancelled; both aggregates pass `job.status == 'cancelled'`.
- [x] M0-T03: New cases in [`test_runner_availability.py`](../../../.github/ci/tests/test_runner_availability.py).
- [x] M0-T04: [CI workflows: Missing macOS runners](../../architecture/CIWorkflows.md#missing-macos-runners).
- [x] M0-T06: Status functions only in `if:`; [`test_workflow_expressions.py`](../../../.github/ci/tests/test_workflow_expressions.py) checks every workflow.
- [ ] M0-T05: Green on this pull request; #48's E2E passes on a re-run after merge.
- [x] M1-T01 (follow-up): When the macOS build gets no runner, the native E2E
  check excuses every macOS pair. #43's runs 50861550005 / 50865024688 failed
  "Complete native E2E matrix" with all 14 macOS pairs missing, although the
  build was excused.
- [x] M1-T02: Green on the follow-up pull request; #43's E2E passes on a
  re-run after merge.

## Evidence ledger

| Milestone | Command | Platform | Result |
| --- | --- | --- | --- |
| M0 | `python3 -m unittest discover -s .github/ci/tests` | Linux | 100 tests pass (first push) |
| M0 | `RUN_CANCELLED=false runner_availability.py --scope e2e` on run 50642617324 (live API) | Linux | 502 at 100 per page, then 50 works; 4 jobs excused, exit 0 |
| M0 | Same with `RUN_CANCELLED=true` | Linux | The 4 jobs reported as failures, exit 1 |
| M0 | First push: macOS and E2E workflows | GitHub | "Workflow file issue": `cancelled()` in `env`, no jobs ran, both required checks never reported |
| M0 | `python3 -m unittest discover -s .github/ci/tests` after the fix | Linux | 106 tests pass; the new scan flags line 179 of the first push's file |
| M1 | Run [50865024688](https://github.com/irregularthanis/ggpo-next/actions/runs/50865024688) (#43), "Complete native E2E matrix" | GitHub | Build excused, then `validate_manifest.py`: "incomplete fixture/scenario reports", the 14 macOS pairs missing; the matrix showed one skipped job named `macos / ${{ matrix.fixture }} / ...` |
| M1 | `python3 -m unittest discover -s .github/ci/tests` | Linux | 116 tests pass (115 with the first commit). With only the `pairs \|= E2E_MACOS_PAIRS` line removed, both new cases fail, the manifest one with the same "incomplete fixture/scenario reports" error |
| M1 | `RUN_CANCELLED=false runner_availability.py --scope e2e --pairs-out` on run 50865024688 (live API) | Linux | Build excused, 14 pairs written, exit 0 |
| M1 | #70's own E2E run [50869694557](https://github.com/irregularthanis/ggpo-next/actions/runs/50869694557), "Complete native E2E matrix" | GitHub | Pass with the "macOS not qualified" warning: the build ran, `macos-15` roles got no runner; 24 jobs excused (no-runner roles and their partners), every other pair passed |
| M1 | #43 rebased onto `master` after #70, E2E run [50901038738](https://github.com/irregularthanis/ggpo-next/actions/runs/50901038738/job/157277187095) | GitHub | Pass on attempt 2 (attempt 1 failed only on a Tailscale connect timeout between two macOS runners); every macOS job without a runner and its partner excused |
| M1 | #43 after the rebase onto #69, E2E run [50976288820](https://github.com/irregularthanis/ggpo-next/actions/runs/50976288820/job/157381085012) | GitHub | Pass: the macOS peer build got no runner and every macOS pair was excused |
