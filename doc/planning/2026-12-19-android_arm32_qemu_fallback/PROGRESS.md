# PROGRESS — armeabi-v7a tests on any arm64 runner

Status: Merged (#57, 2026-12-19); open: M0-T05

[Product brief](PRD.md) · [Technical plan](TECH_PLAN.md)

## Contents

- [Milestones](#milestones)
- [Evidence ledger](#evidence-ledger)

## Milestones

- [x] M0-T01: `arm32_exec.sh` probe and qemu fallback.
- [x] M0-T02: Android test job runs it before CTest for armeabi-v7a.
- [x] M0-T03: Script, workflow and routing tests.
- [x] M0-T04: Testing.md and CIWorkflows.md.
- [ ] M0-T05: A CI run that takes the qemu path.

## Evidence ledger

| Milestone | Command | Platform | Result |
| --- | --- | --- | --- |
| M0 | `python3 -m unittest discover -s .github/ci/tests` | Linux x86_64 | Passes; workflow and routing tests fail against the previous files |
| M0 | `ctest --test-dir build/android` on run 50522074815's armeabi-v7a build, binaries under `qemu-arm-static` 8.2.2 | Docker `ubuntu:24.04`, x86_64, 2 CPUs | 35/35 pass, 20.8 s |
