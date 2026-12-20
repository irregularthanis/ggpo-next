# PRD — armeabi-v7a tests under qemu on x86_64

Status: In review

[Technical plan](TECH_PLAN.md) · [Progress](PROGRESS.md)

## Contents

- [Motivation](#motivation)
- [Outcomes](#outcomes)
- [Out of scope](#out-of-scope)

## Motivation

`Android tests (armeabi-v7a)` ran on `ubuntu-24.04-arm` with a qemu fallback
(#57) for machines that refuse 32-bit ARM. On some of those machines the
fallback cannot work: qemu-arm forwards bionic's startup
`personality(PER_LINUX32)` call to the kernel, which rejects it, so every test
binary aborts. Whether a run passed depended on which machine it got.

| Pull request | Run / job | Result |
| --- | --- | --- |
| #62 | 50582817838 / 156080129164 | `mode=qemu`, every test aborted; passed on re-run (`mode=native`) |
| #63 | 50585498762 | 68 × "error setting PER_LINUX32 personality"; passed on re-run (`mode=native`) |
| #45 | 50588801900 / 156102993961 | 88 × the same; passed on re-run (`mode=native`) |
| #47 | 50638656722 / 156256198641 | 90 × the same |

## Outcomes

- The armeabi-v7a tests run under qemu-user on x86_64 every time, so the
  result no longer depends on the runner machine.
- A probe that starts under qemu but crashes fails at the probe step with a
  clear message instead of reporting `mode=qemu` and failing every test.

## Out of scope

- Native 32-bit ARM execution in CI (only some arm64 machines offered it).
- arm64-v8a and x86_64 lanes (unchanged, native).
