# PRD — Second repository audit before 1.1.0

Status: In review

[Technical plan](TECH_PLAN.md) · [Progress](PROGRESS.md)

## Contents

- [Motivation](#motivation)
- [Outcomes](#outcomes)
- [Out of scope](#out-of-scope)

## Motivation

After the [first consistency pass](../2026-12-22-consistency_pass/PRD.md)
merged (#73, #74, #75, with #77 and #79), four read-only reviews compared
`master` at `dd7857f` with itself: the library and its API docs; the build,
packaging and guides; CI, tests and the E2E harness; and the samples, the
matchmaking server, Terraform and the planning trios. They found 66 issues
(63 distinct); the severe ones were re-checked against the code.

| Area | Examples |
| --- | --- |
| A. Library | A spectator that stops acknowledging for about 1 s stops the host; a crafted input packet writes past the 18-byte input buffer; `ggpo_add_local_input`, `num_players` and SyncTest `frames` are not range-checked |
| B. Build and release | Linux packages take their version from `project()`, not the tag; the default build can run CTest before three test programs link |
| C. CI and E2E | The rendezvous cleanup can fail the required E2E check, and cannot run on a cancelled run |
| D. Infrastructure | A server placed by the capacity fallback is destroyed and recreated by the next apply |
| E. Samples | The matchmaking client ignores "server full"; Win32 and SDL Vector War do not bound player and spectator counts |
| F. Planning and docs | Merged trios still "In review"; stale deploy text; docs that state what the code does not do |

A third pass, after #80 and #81 merged, ran the same four reviews on
`master` at `13a3079` and found 54 more issues. Nine are in the library, and
three of those came from #81 itself: its connect-status check drops a
3–4 player peer's input, and the backend's input-size check runs after the
endpoint has moved on. Milestone M6 fixes the library ones first, as a
follow-up to M1 (F1–F10); the others join M2–M5 by area.

**Golden rule (owner, 2026-12-22):** every fix must stay compatible with the
planned Frame Perfect port. Each change records its effect on Frame Perfect,
checked against Frame Perfect's
[`ggpo_bridge.cpp`](https://github.com/Frame-Perfect-BR/frame-perfect-rollback-netcode/blob/main/rollback_netcode/core/ggpo_bridge.cpp)
and its vendored GGPO patches.

## Outcomes

- The library rejects bad arguments and bad packets with error codes instead of
  overrunning memory or stopping the process.
- Valid traffic is never dropped by those checks, in games of any size, and
  the frame delay has a documented, configurable bound.
- The 1.1.0 packages are named and versioned from the tag on every platform.
- CI cleanup and routing do what the docs say.
- The matchmaking server keeps its placement across applies.
- The docs and planning trios describe the repository as it is.

## Out of scope

- The 1.1.0 version bump and the hard-coded `1.0.0` names in the guides.
- Acting on a `false` return from `save_game_state` or `load_game_state`
  (D2: documented as ignored instead).
- Role 1's 20-minute limit in the main E2E matrix (D4: left as is).
- Sending the players' disconnect state to spectators (a wire change).
- The `PASS_REGULAR_EXPRESSION` rule for older contracts, and the release notes
  body's table of contents.
