# PROGRESS — Diagnose the intermittent macOS loopback failures

Status: Merged (#59, 2026-12-20); open: M0-T05

[Product brief](PRD.md) · [Technical plan](TECH_PLAN.md)

## Contents

- [Milestones](#milestones)
- [Evidence ledger](#evidence-ledger)

## Milestones

- [x] M0-T01: Manual workflow and repeat script.
- [x] M0-T02: Tests for the script, the workflow and the routing.
- [x] M0-T03: CIWorkflows.md and Testing.md.
- [x] M0-T04: First run (after merge: `workflow_dispatch` needs the workflow on `master`).
- [ ] M0-T05: Read the evidence and plan the fix.

## Evidence ledger

| Milestone | Command | Platform | Result |
| --- | --- | --- | --- |
| M0 | `python3 -m unittest discover -s .github/ci/tests` | Linux | 53 tests pass; without the routing entry, 2 fail |
| M0 | Same, in Docker `ubuntu:24.04` (`/bin/sh` is dash, as on the runner) | Linux | Pass; the first version's `/bin/sh` stub lost `ggpo.log` under dash, now a bash stub |
| M0-T04 | `workflow_dispatch` on `master`: runs [50561118482](https://github.com/irregularthanis/ggpo-next/actions/runs/50561118482) and [50583513445](https://github.com/irregularthanis/ggpo-next/actions/runs/50583513445) | GitHub | Both succeeded (2026-12-20) |
