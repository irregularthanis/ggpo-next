# PRD — Public game: excuse a missing macOS runner

Status: In review

[Technical plan](TECH_PLAN.md) · [Progress](PROGRESS.md)

## Contents

- [Motivation](#motivation)
- [Outcomes](#outcomes)
- [Out of scope](#out-of-scope)
- [Decisions](#decisions)

## Motivation

After #43 merged, "Complete infrastructure checks" failed on `master`
(run [50985546439](https://github.com/irregularthanis/ggpo-next/actions/runs/50985546439),
attempt 1). The only cause was a missing macOS runner. The public
multi-platform game is one four-player match, and "Play as macos" was never
acquired by a runner (job 157404517468, "not acquired" annotation). The Linux,
Windows and Android players waited for it and failed with "rendezvous
deployment was not published before deadline". The same check had passed on
the seven earlier `master` pushes.

The macOS and native E2E aggregates already excuse missing macOS runners
(#54, #68, #70); the public game did not.

```mermaid
sequenceDiagram
    participant L as Play as linux / windows / android
    participant M as Play as macos
    participant F as Complete public multi-platform game
    participant I as Complete infrastructure checks
    Note over M: never acquired by a runner
    L->>L: wait for the full match until the deadline
    L-->>F: failure
    M-->>F: cancelled
    F-->>I: failure (before) / pass with a warning (after)
```

## Outcomes

- When GitHub gives no runner to the macOS build or the macOS player, the
  public game passes with a "macOS not qualified" warning and a summary saying
  the match was not played; so does "Complete infrastructure checks".
- Unchanged: when the macOS player gets a runner, the game must be played and
  validated as before, and every failure counts. Failed Linux, Windows or
  Android builds, the lobby probe and the match's validation are never
  excused.

## Out of scope

- A three-player fallback match when macOS is missing (offered, not chosen).
- Runner shortages themselves, and other platforms.

## Decisions

| ID | Decision | Choice | Decided |
| --- | --- | --- | --- |
| D1 | What a missing macOS runner does to the public game | (a) Excused like the other macOS aggregates: if macOS gets no runner the run passes with a warning, if it gets one the game runs normally. (b) Play a three-player match without macOS. (a), owner's choice | 2026-12-22 |
