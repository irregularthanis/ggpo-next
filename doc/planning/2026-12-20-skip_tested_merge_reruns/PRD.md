# PRD — Skip master runs that repeat a tested merge

Status: Merged (#62, 2026-12-20)

[Technical plan](TECH_PLAN.md) · [Progress](PROGRESS.md)

## Contents

- [Motivation](#motivation)
- [Outcomes](#outcomes)
- [Out of scope](#out-of-scope)

## Motivation

The `master` ruleset no longer requires a branch to be up to date before it
merges, so every testing workflow runs again on the `master` push: that run is
the only test of the merged code when `master` moved after the pull request's
last run. When the pull request was up to date, the second run tests the very
same tree and only holds runners, the scarce macOS ones above all.

| Merge | Evidence |
| --- | --- |
| #61 (`d9b09e0`) | Its tree `625204eb` equals its pull-request head `10a17a2`'s tree, and the previous `master` `aba21f6` is an ancestor of that head. The pull request's Linux, macOS and E2E runs (50561820307, 50561820349, 50561820414) passed every job; the push started all seven testing workflows again (runs 50582189617, 50582189637, …) |
| #61's pull-request E2E run | Its macOS pairs failed only because another macOS workload held the account's five macOS runners: the roles of each pair started about 20 minutes apart |

## Outcomes

- A `master` push skips a testing workflow when that workflow's pull-request
  run passed every job on exactly the tree that landed; the required
  aggregate check still reports and passes.
- Whenever the trees differ, the pull-request run was partial, failed, came
  from a fork or another workflow, the merge was a squash, or the check
  cannot be made, the push runs everything, as before.
- The skip names the pull-request run it relied on.

## Out of scope

- Infrastructure: its `master` run applies and verifies the deployment.
- A merge queue, or bringing back the up-to-date requirement.
- Manual and scheduled runs, which always run everything.
