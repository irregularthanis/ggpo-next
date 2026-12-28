# PROGRESS — Pull-request plans use the pinned server image

Status: Merged (#79, 2026-12-22)

[Product brief](PRD.md) · [Technical plan](TECH_PLAN.md)

## Contents

- [Milestones](#milestones)
- [Evidence ledger](#evidence-ledger)

## Milestones

- [x] M0-T01: The `plan` job passes no `container_image`.
- [x] M0-T02: [`test_infrastructure_plan.py`](../../../.github/ci/tests/test_infrastructure_plan.py).
- [x] M0-T03: Terraform README, CI workflows and Testing docs.
- [x] M0-T04: This pull request's `Plan real infrastructure` job reports no changes.
- [x] M0-T05: Pull-request CI green.

## Evidence ledger

| Milestone | Command | Platform | Result |
| --- | --- | --- | --- |
| M0 | Plan on #75, run [51138321885](https://github.com/irregularthanis/ggpo-next/actions/runs/51138321885) | OCI | `Plan: 1 to add, 0 to change, 1 to destroy` with the placeholder |
| M0 | Last eight `master` applies, through run [51138314281](https://github.com/irregularthanis/ggpo-next/actions/runs/51138314281) | OCI | `0 added, 0 changed, 0 destroyed` |
| M0-T02 | `test_infrastructure_plan.py` against the old workflow, then the new one | Linux | 1 failure (`plan` passes `container_image`); 3 of 3 pass |
| M0 | `python3 -m unittest discover -s .github/ci/tests` | Linux | 128 tests pass |
| M0-T04 | `Plan real infrastructure` on this pull request, run [51141361326](https://github.com/irregularthanis/ggpo-next/actions/runs/51141361326) (job [157938425120](https://github.com/irregularthanis/ggpo-next/actions/runs/51141361326/job/157938425120)) | OCI | `Server image: pinned default from envs/prod/variables.tf`; `No changes. Your infrastructure matches the configuration.` |
| M0-T05 | Checks on this pull request at `ca8ab26` | All | 24 pass, 24 skipped (areas this change does not touch), none failing |
