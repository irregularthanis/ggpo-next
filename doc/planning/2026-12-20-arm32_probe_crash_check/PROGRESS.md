# PROGRESS — armeabi-v7a probe fails clearly when qemu cannot run the tests

Status: Merged (#66, 2026-12-20); open: M0-T04

[Product brief](PRD.md) · [Technical plan](TECH_PLAN.md)

## Contents

- [Milestones](#milestones)
- [Evidence ledger](#evidence-ledger)

## Milestones

- [x] M0-T01: `arm32_exec.sh` fails when the probe crashes under qemu.
- [x] M0-T02: New cases in [`test_arm32_exec.py`](../../../.github/ci/tests/test_arm32_exec.py);
  host-based skip.
- [x] M0-T03: [Testing: Android CI lanes](../../architecture/Testing.md#android-ci-lanes).
- [ ] M0-T04: The Android workflow passes on this pull request.

## Evidence ledger

| Milestone | Command | Platform | Result |
| --- | --- | --- | --- |
| M0 | `python3 -m unittest discover -s .github/ci/tests -p test_arm32_exec.py` | Linux x86_64 | 7 tests pass |
| M0 | Same, against the previous `arm32_exec.sh` | Linux x86_64 | `test_a_probe_that_aborts_under_qemu_fails_clearly` fails: the old script reported `mode=qemu` |
| M0 | `python3 -m unittest discover -s .github/ci/tests` | Linux x86_64 | Pass |
