# PROGRESS — Repository consistency pass before 1.1.0

Status: In review

[Product brief](PRD.md) · [Technical plan](TECH_PLAN.md)

## Contents

- [Milestones](#milestones)
- [Evidence ledger](#evidence-ledger)

## Milestones

- [x] M0-T01: Header and `platform.h` comments: event codes, network stats,
  SyncTest, `disconnect_flags`, timeouts, diagnostics, spectator handles,
  "since 1.1.0" blocks.
- [x] M0-T02: API, Networking and Runtime docs, including the `main.cpp` and
  `ggponet.h` line links.
- [x] M0-T03: Build, Developer Guide (EN, JA) and Vector War: clang-cl and
  `/GL`, Android page-size flag, release image reproduction, archive names,
  glibc 2.39 for the Linux sample, APK build, bomb input, macOS `share/GGPO`.
- [x] M0-T04: Testing and CI workflows: routing, master pushes, aggregates,
  tables, workflow and CMake comments.
- [x] M0-T05: Terraform README and example tfvars.
- [x] M0-T06: Trio statuses and verified ticks; `AGENTS.md` wording.
- [x] M0-T08: `test_android_sanitizer_options.py` (from #72) used `/tmp/...`,
  which is not absolute on Windows, so `ci_area_rules_contract` failed on
  the Windows and MinGW lanes; the test now uses the host's temp directory.
- [ ] M0-T07: Pull-request CI green.
- [ ] M1-T01: SyncTest `Logv` override, mismatch messages, with a test.
- [ ] M1-T02: Input-size limits enforced and documented, with a test.
- [ ] M1-T03: CMake default build type and minimum version.
- [ ] M2-T01: Linux CI runs every Vector War test the docs list.
- [ ] M2-T02: Apple adapter routing, prefixed-test labels, Infrastructure paths.

## Evidence ledger

| Milestone | Command | Platform | Result |
| --- | --- | --- | --- |
| M0 | Four read-only reviews of `master` at `97cdb29` | Linux | 79 findings; the ones used here re-checked against the code |
| M0 | `python3 -m unittest discover -s .github/ci/tests` | Linux | Pass |
| M0-T08 | #73's first Windows and MinGW runs ([51100902476](https://github.com/irregularthanis/ggpo-next/actions/runs/51100902476), [51100902553](https://github.com/irregularthanis/ggpo-next/actions/runs/51100902553)) | Windows, MinGW | `FAIL: test_existing_forwarding_is_unchanged`; fixed in the next commit |
