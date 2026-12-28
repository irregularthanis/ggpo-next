# PROGRESS — Code follow-ups from the 1.1.0 documentation pass

Status: Merged (#72, 2026-12-22); open: M0-T08

[Product brief](PRD.md) · [Technical plan](TECH_PLAN.md)

## Contents

- [Milestones](#milestones)
- [Evidence ledger](#evidence-ledger)

## Milestones

- [x] M0-T01: `ggponet.h` comments for `ggpo_log` and `ggpo_set_frame_delay`.
- [x] M0-T02: `ggpo_client_chat` removed; `check_exports.py` rejects mangled
  global `ggpo_*` functions.
- [x] M0-T03: Android sanitizer options set in the workflow and forwarded by
  the launcher; [`test_android_sanitizer_options.py`](../../../.github/ci/tests/test_android_sanitizer_options.py).
- [x] M0-T04: `cross_host_*` labels; [`test_test_labels.py`](../../../.github/ci/tests/test_test_labels.py).
- [x] M0-T05: `deploy-matchmaking.yml` input description.
- [x] M0-T06: Testing, Developer Guide and README (EN, JA).
- [x] M0-T07: Pull-request CI green.
- [ ] M0-T08: A dispatched `sanitizer-qualification.yml` run on this branch
  passes with the new Android options.

## Evidence ledger

| Milestone | Command | Platform | Result |
| --- | --- | --- | --- |
| M0-T02 | `check_exports.py` on a Release shared build before the removal | Linux | Exit 1: `C++-mangled ggpo_ export: _Z16ggpo_client_chatP11GGPOSessionPc`, nothing else |
| M0-T02 | `check_exports.py` on a Release shared build after the removal | Linux | Exit 0 |
| M0-T03 | `test_android_sanitizer_options.py` with the workflow change reverted, then the launcher change reverted, then both applied | Linux | 1 failure; 2 errors (no `forwarded_environment`); OK |
| M0-T04 | `test_test_labels.py` with the CMake labels reverted, then applied | Linux | Fails listing the four `cross_host_*` tests; OK |
| M0 | `python3 -m unittest discover -s .github/ci/tests` | Linux | 123 tests pass |
| M0 | Release shared build with tests and Vector War, `ctest -j2` | Linux | 59 of 59 pass, including `linux_exports`; `ctest -N -L portable` lists the four `cross_host_*` tests |
| M0-T07 | [#72](https://github.com/irregularthanis/ggpo-next/pull/72) checks | GitHub | Merged 2026-12-22 with every required check passing |
