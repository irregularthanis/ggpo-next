# PRD — armeabi-v7a tests on any arm64 runner

Status: Merged (#57, 2026-12-19)

[Technical plan](TECH_PLAN.md) · [Progress](PROGRESS.md)

## Contents

- [Motivation](#motivation)
- [Outcomes](#outcomes)
- [Out of scope](#out-of-scope)

## Motivation

"Android tests (armeabi-v7a)" runs 32-bit ARM binaries on `ubuntu-24.04-arm`.
On 2026-12-19 it failed in four runs and passed in one, with the same build
configuration each time:

| Run | Branch | Result |
| --- | --- | --- |
| 50510610496 | `ci/macos-runner-tolerance` (#54) | Every test binary: "Exec format error" |
| 50521947722 | `fix/embedder-delay-increase` | Same |
| 50521946252 | `feat/embedder-release-packaging` | Same |
| 50526888828 | `fix/rendezvous-rate-limit` (#56) | Same (job 155907780428) |
| 50522074815 | `test/embedder-support-m0` (#45) | Passed |

The arm64-v8a and x86_64 jobs passed in all five. Some machines behind the
arm64 label do not execute 32-bit ARM, and the workflow assumed all do.

## Outcomes

- The armeabi-v7a tests pass or fail on their merits, whichever machine runs them.
- Native execution where the machine supports it; emulation only where it does not.
- The log says which one ran.

## Out of scope

- Running armeabi-v7a on a different runner label.
- The other ABIs, which run natively everywhere.
