# PROGRESS — Shorter macOS partner waits in the native E2E matrix

Status: Merged (#77, 2026-12-22); open: M0-T06

[Product brief](PRD.md) · [Technical plan](TECH_PLAN.md)

## Contents

- [Milestones](#milestones)
- [Evidence ledger](#evidence-ledger)

## Milestones

- [x] M0-T01: `execute-macos` waits 12 minutes (role 2) and 15 (role 1).
- [x] M0-T02: `macos-macos` role 2 runs on `macos-15`.
- [x] M0-T03: New cases in
  [`test_e2e_matrix.py`](../../../.github/ci/tests/test_e2e_matrix.py).
- [x] M0-T04: Cross-platform testing, CI workflows and Testing docs.
- [x] M0-T05: Pull-request CI green.
- [ ] M0-T06: A `master` run where a macOS half never starts releases its
  partner after 12 or 15 minutes.

## Evidence ledger

| Milestone | Command | Platform | Result |
| --- | --- | --- | --- |
| M0 | Job queue times from every completed run, 2026-12-08 to 12-22, through the Actions API | — | The tables in the [PRD](PRD.md#motivation) |
| M0-T03 | `test_e2e_matrix.py` against the old workflow, then the new one | Linux | 3 failures (both `macos-macos` role 2 runners, the macOS waits); 7 of 7 pass |
| M0 | `python3 -m unittest discover -s .github/ci/tests` | Linux | 125 tests pass (on `master`) |
| M0-T05 | Checks on #77 at `7b7b164`; E2E run [51123149130](https://github.com/irregularthanis/ggpo-next/actions/runs/51123149130) | All | 64 pass, 16 skipped, 1 cancelled (macOS peer build without a runner, excused) |
