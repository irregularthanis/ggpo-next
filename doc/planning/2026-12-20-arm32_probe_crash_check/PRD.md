# PRD — armeabi-v7a probe fails clearly when qemu cannot run the tests

Status: Merged (#66, 2026-12-20)

[Technical plan](TECH_PLAN.md) · [Progress](PROGRESS.md)

## Contents

- [Motivation](#motivation)
- [Outcomes](#outcomes)
- [Out of scope](#out-of-scope)

## Motivation

`Android tests (armeabi-v7a)` runs on `ubuntu-24.04-arm` (#57). Where the
machine refuses 32-bit ARM, `arm32_exec.sh` switches to qemu-user. On some of
those machines qemu cannot work: qemu-arm forwards bionic's startup
`personality(PER_LINUX32)` call to a kernel without AArch32, which rejects it.
The probe only checked that a binary starts, so it reported `mode=qemu` and
then every test aborted.

| Pull request | Run | What the log showed |
| --- | --- | --- |
| #62 | 50582817838 | `mode=qemu`, then every test aborted |
| #63 | 50585498762 | 68 × "error setting PER_LINUX32 personality" |
| #45 | 50588801900 | 88 × the same |
| #47 | 50638656722 | 90 × the same |

Each passed on re-run, on a machine with native AArch32. The owner keeps the
native arm64 runner (an x86_64 qemu lane, #65, was closed).

## Outcomes

- On such a machine the probe step fails with "start under qemu-arm but
  crash", the probe's own output, and the remedy (re-run), instead of
  `mode=qemu` followed by every test aborting.
- Machines that run 32-bit ARM natively, and machines where qemu works, are
  unaffected.

## Out of scope

- Making those machines pass (they cannot run 32-bit ARM, natively or under qemu-user).
- Moving the lane to another runner.
