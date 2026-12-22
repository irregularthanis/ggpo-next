# PRD — Disconnect before any input

Status: Approved 2026-12-21 (D1 and D2 decided). Fix in #43, for 1.1.0. Merged 2026-12-22.

[Technical plan](TECH_PLAN.md) · [Progress](PROGRESS.md)

## Contents

- [Scope](#scope)
- [Motivation](#motivation)
- [Outcomes](#outcomes)
- [Success and constraints](#success-and-constraints)
- [Decisions](#decisions)
- [Downstream](#downstream)

## Scope

A peer that is disconnected before any of its input was received must
produce `GGPO_EVENTCODE_DISCONNECTED_FROM_PEER` and let the session go on,
instead of stopping the process in an `ASSERT`. Covers every path that
disconnects a remote queue: the disconnect timeout, a goodbye or remote
disconnect notice, and `ggpo_disconnect_player`.

Excluded: any public API, ABI, export or wire format change; changes to
prediction or rollback outside this case.

The plan was written against `e5a8b79`; the fix lands on `master` at
`6cd5e46`, where the same code is unchanged apart from line numbers.

## Motivation

Frame Perfect's ROM-free netcode suite found that its vendored GGPO crashes
when the opponent completes the sync handshake but disappears before sending
its first input (`session_no_input_disconnect`, 3 of 3 runs). ggpo-next has
the same code, reproduced by the
[`no-input-disconnect`](../../../tests/smoke/embedder_contracts.py) contract:

```mermaid
sequenceDiagram
    participant B as Player 1<br/>(leaves)
    participant A as Player 2<br/>backend
    participant S as Sync

    B->>A: sync handshake
    Note over A,B: both RUNNING
    B--xA: leaves before<br/>its first input
    A->>S: frames 0..7 on<br/>prediction, then barrier
    Note over A: disconnect timeout,<br/>goodbye, or<br/>ggpo_disconnect_player
    A->>S: AdjustSimulation(-1)<br/>(last frame received = -1)
    S->>S: FindSavedFrameIndex(-1)
    Note over S: ASSERT(false):<br/>process exits
```

A player whose opponent quits, crashes or loses the network in the window
between sync and the first input loses the game process instead of seeing a
disconnect. Packet loss widens the window, because it delays the first input.

## Outcomes

- Disconnecting a remote queue that has no received input re-simulates from
  frame 0 with that player's inputs marked disconnected, raises
  `GGPO_EVENTCODE_DISCONNECTED_FROM_PEER` once, and keeps the session running.
- The remaining player's game continues and its checksum matches a run where
  the disconnected player was disconnected from frame 0 (zero inputs, its
  disconnect bit set).
- The same holds for the disconnect timeout, a goodbye from the leaving peer,
  and `ggpo_disconnect_player` called before any input arrived.
- A regression test reproduces the crash on the current code and passes after
  the fix, on every CI platform.

## Success and constraints

| Contract | Baseline (`master`) | Target | Validation |
| --- | --- | --- | --- |
| No-input disconnect | `ASSERT` in `Sync::FindSavedFrameIndex`, process exits | One disconnect event, session continues to its last frame | [`no-input-disconnect`](../../../tests/smoke/embedder_contracts.py) contract, three cases, on every native lane |
| Determinism | — | Checksum equals a reference with the player disconnected from frame 0 | The same contract (`reference_checksum`); [`sync_contract`](../../../tests/unit/sync_contract_test.cpp) |
| Other disconnects | Pass | Unchanged | `close-notice`, peer contracts, E2E |
| Public surface | — | No API, ABI, export or wire change | Export and layout baselines unchanged |
| Existing tests | — | Kept; new cases added, none rewritten | Diff review |

## Decisions

| # | Question | Options | Recommendation | Owner's decision |
| --- | --- | --- | --- | --- |
| D1 | Where does the frame -1 rollback target become frame 0? | (a) `Peer2PeerBackend::DisconnectPlayerQueue`; (b) inside `Sync::LoadFrame` or `FindSavedFrameIndex`; (c) skip the rollback when the target is below 0 | (a): the one place that turns a disconnect into a rollback target; the `Sync` assertion stays meaningful for any other unsaved frame; (c) is correct only while predicted and disconnected inputs are both zero | (a), 2026-12-21 |
| D2 | The three-player variant (the `PollNPlayers` path) | (a) build a three-player peer fixture in this change; (b) cover it with the shared clamp and the two-player cases now, and add a three-player fixture as its own change | (b): the fix is in `DisconnectPlayerQueue`, which every path calls; the peer fixture is two-player only; three- and four-player sessions run only through Vector War's matchmaking loopback, which has no hook to leave before the first input ([Testing.md](../../architecture/Testing.md#current-limits-and-follow-ups)) | (b), 2026-12-21: a three-player fixture is its own change |

## Downstream

Frame Perfect keeps its vendored GGPO unchanged and pins the crash with
`session_no_input_disconnect --known-crash`, which fails once the fixed
ggpo-next is in use, so the expectation is removed during its migration to
1.1.0 ([embedder support](../2026-12-14-embedder_support/PRD.md), M6).
