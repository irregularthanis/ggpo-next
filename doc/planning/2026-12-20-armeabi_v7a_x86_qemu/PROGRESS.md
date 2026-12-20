# PROGRESS — armeabi-v7a tests under qemu on x86_64

Status: In review

[Product brief](PRD.md) · [Technical plan](TECH_PLAN.md)

## Contents

- [Milestones](#milestones)
- [Evidence ledger](#evidence-ledger)

## Milestones

- [x] M0-T01: armeabi-v7a test lane on `ubuntu-24.04`.
- [x] M0-T02: `arm32_exec.sh` fails clearly when the probe crashes under qemu.
- [x] M0-T03: New cases in [`test_arm32_exec.py`](../../../.github/ci/tests/test_arm32_exec.py).
- [x] M0-T04: [Testing: Android](../../architecture/Testing.md#android)
  and [CI workflows: Android compatibility](../../architecture/CIWorkflows.md#android-compatibility).
- [ ] M0-T05: The armeabi-v7a lane passes with `mode=qemu` on the pull request.

## Evidence ledger

| Milestone | Command | Platform | Result |
| --- | --- | --- | --- |
| M0 | `python3 -m unittest discover -s .github/ci/tests -p test_arm32_exec.py` | Linux x86_64 | 8 tests pass |
| M0 | Same, against the previous `arm32_exec.sh` | Linux x86_64 | `test_a_probe_that_aborts_under_qemu_fails_clearly` fails: the old script reported `mode=qemu` |
| M0 | `python3 -m unittest discover -s .github/ci/tests` | Linux x86_64 | Pass |
