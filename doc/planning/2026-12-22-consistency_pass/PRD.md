# PRD — Repository consistency pass before 1.1.0

Status: Merged (#73, #74, #75, 2026-12-22)

[Technical plan](TECH_PLAN.md) · [Progress](PROGRESS.md)

## Contents

- [Motivation](#motivation)
- [Outcomes](#outcomes)
- [Out of scope](#out-of-scope)

## Motivation

After #52 and #72, four read-only reviews compared the whole repository with
itself on `master` at `97cdb29`: the public API against the code, the build and
packaging against their docs, CI and tests against Testing and CI workflows,
and the samples, services, Terraform, planning trios and Japanese pages.
They found 79 inconsistencies; each one used here was checked against the code.

| Kind | Examples |
| --- | --- |
| Code bugs | SyncTest's `Logv` never overrides the base, so `ggpo_log` never reaches `synclogs/`; a session with spectators copies `input_size × players` bytes into an 18-byte buffer; SyncTest prints "matches" right after a mismatch; the CMake default build type never applies |
| Tests that never run | Linux CI skips the headless Vector War tests and the frontend smoke; a change to the Apple adapter skips the native E2E matrix |
| Wrong header comments and docs | A nonexistent event name, a wrong `disconnect_flags` example, `kbps_sent` units, `recv_queue_len` that is always 0, the peer state machine, the Android build flags, the Vector War glibc floor |
| Planning | Thirteen trios still "In review" although merged |

## Outcomes

- The header, the architecture docs, the Developer Guide (EN, JA) and the
  READMEs describe what the code does.
- The bugs above are fixed, each with a test, and recorded where an embedder
  can see a change.
- The tests the docs list run in CI where they say.
- Every trio's status says whether its PR merged and which tasks remain.

## Out of scope

- Hiding internal C++ symbols in POSIX shared builds.
- Implementing `recv_queue_len`; it is documented as reserved.
- Changing the MSVC `/GL` flag (the docs now state what it requires).
- The `PASS_REGULAR_EXPRESSION` rule in `AGENTS.md`, which most existing
  contracts do not meet; changing the rule or the tests is a separate decision.
- The 1.1.0 release (embedder support M6).
