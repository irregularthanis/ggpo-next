# TECH_PLAN — Disconnect before any input

Status: Implemented in #43 (D1 and D2 decided 2026-12-21). Merged 2026-12-22.

[Product brief](PRD.md) · [Progress](PROGRESS.md)

## Contents

- [Verified baseline](#verified-baseline)
- [Design](#design)
  - [Rollback target](#rollback-target)
  - [Alternatives](#alternatives)
- [Tests](#tests)
  - [Peer contract](#peer-contract)
  - [Sync unit case](#sync-unit-case)
  - [Changes from the first draft](#changes-from-the-first-draft)
- [Rollout](#rollout)
- [Risks](#risks)

## Verified baseline

Facts from `master` at `6cd5e46` (the first draft cited `e5a8b79`; the code
is the same, the lines moved):

| Fact | Where |
| --- | --- |
| Every queue starts with `last_frame = -1`; it rises only when an input from that queue arrives | [`p2p.cpp:52`](../../../src/lib/ggpo/backends/p2p.cpp#L52) |
| The disconnect timeout and a goodbye raise the endpoint's `Disconnected` event, which calls `DisconnectPlayer` | [`p2p.cpp:494-495`](../../../src/lib/ggpo/backends/p2p.cpp#L494-L495) |
| `DisconnectPlayer` (also `ggpo_disconnect_player`) passes the queue's own `last_frame` | [`p2p.cpp:594`](../../../src/lib/ggpo/backends/p2p.cpp#L594) |
| `Poll2Players` passes `total_min_confirmed`, `PollNPlayers` passes `queue_min_confirmed`; both can be -1 | [`p2p.cpp:279`](../../../src/lib/ggpo/backends/p2p.cpp#L279), [`p2p.cpp:324`](../../../src/lib/ggpo/backends/p2p.cpp#L324) |
| `DisconnectPlayerQueue` rolls back whenever the target is below the current frame | [`p2p.cpp:600`](../../../src/lib/ggpo/backends/p2p.cpp#L600) |
| `Sync::AdjustSimulation` loads the target frame; `FindSavedFrameIndex` reaches `ASSERT(false)` for a frame never saved | [`sync.cpp:152`](../../../src/lib/ggpo/sync.cpp#L152), [`sync.cpp:246`](../../../src/lib/ggpo/sync.cpp#L246) |
| Frame 0 is always saved: `AddLocalInput` saves it before the first advance | [`sync.cpp:66`](../../../src/lib/ggpo/sync.cpp#L66) |
| With nothing confirmed from a peer, the prediction barrier stops the session at `_max_prediction_frames`; the ring holds `MAX_PREDICTION_FRAMES + 2` frames, so frame 0 is still there | [`sync.cpp:61`](../../../src/lib/ggpo/sync.cpp#L61), [`sync.h:75`](../../../src/lib/ggpo/sync.h#L75) |
| A disconnected player's inputs are zero after `last_frame`, and inputs predicted for a player who never sent any are zero too, so re-simulating from frame 0 changes only the disconnect flags | `Sync::SynchronizeInputs` |

```mermaid
flowchart TD
    T["Disconnect timeout<br/>or goodbye"] --> E["Endpoint event<br/>Disconnected"]
    E --> DP["DisconnectPlayer"]
    API["ggpo_disconnect_player"] --> DP
    DP -->|"last_frame (-1)"| DQ["DisconnectPlayerQueue"]
    P2["Poll2Players"] -->|"total_min_confirmed"| DQ
    PN["PollNPlayers"] -->|"queue_min_confirmed"| DQ
    DQ --> AS["Sync::AdjustSimulation"]
    AS --> FS["FindSavedFrameIndex"]
```

## Design

### Rollback target

`DisconnectPlayerQueue` stores `syncto` in `last_frame` unchanged (-1
included, so the player's inputs are disconnected from frame 0) but rolls
back to `max(syncto, 0)`.

Before ([`p2p.cpp`](../../../src/lib/ggpo/backends/p2p.cpp), `master`):

```cpp
_local_connect_status[queue].disconnected = 1;
_local_connect_status[queue].last_frame = syncto;

if (syncto < framecount) {
   _sync.AdjustSimulation(syncto);   // syncto == -1: ASSERT in Sync
}
```

After:

```cpp
_local_connect_status[queue].disconnected = 1;
_local_connect_status[queue].last_frame = syncto;

const int seek_to = syncto < 0 ? 0 : syncto;
if (seek_to < framecount) {
   _sync.AdjustSimulation(seek_to);
}
```

At frame 0 (`framecount == 0`) nothing was simulated, so nothing is replayed.

### Alternatives

Decided in the PRD's [D1](PRD.md#decisions):

- Clamp inside `Sync::LoadFrame` or `FindSavedFrameIndex`: hides genuine
  bugs elsewhere that ask for an unsaved frame; the `ASSERT` stays meaningful
  for those.
- Skip the adjustment when `syncto < 0`: correct today only because predicted
  and disconnected inputs are both zero; the rollback keeps the code correct
  if prediction changes.

## Tests

### Peer contract

[`embedder_contracts.py`](../../../tests/smoke/embedder_contracts.py) gains
`no-input-disconnect`, registered as
`<platform>_embedder_no-input-disconnect` on the
`<platform>_app_peer_smoke` build. Player 1 completes the handshake, waits
until player 2 is playing, and leaves before its first input. Player 2 plays
120 frames.

| Case | Player 1 (`GGPO_SMOKE_NO_INPUT_ROLE`) | Player 2 | Path |
| --- | --- | --- | --- |
| `timeout` | `leave`: exits without closing | `stay`, disconnect timeout 1000 ms | Endpoint timeout → `DisconnectPlayer` |
| `goodbye` | `quit`: closes its session | `stay` | Goodbye → `DisconnectPlayer` |
| `disconnect-player` | `leave` | `drop`: `ggpo_disconnect_player` once the prediction window is full and 1 s has passed; timeout 60 s | `ggpo_disconnect_player` |

Each case passes when player 1 played 0 frames and player 2 reached frame
120 with one running event, one disconnect event, and a checksum equal to
`reference_checksum` (the fixture's own replay with player 1's inputs zero
and its disconnect bit set from frame 0). The contract passes only when all
three pass, and reports `master-failure` only when all three stop in the
`sync.cpp` assertion.

```mermaid
sequenceDiagram
    participant R as embedder_contracts.py
    participant L as Player 1
    participant S as Player 2

    R->>L: leave / quit
    R->>S: stay / drop
    L->>S: handshake
    S->>L: inputs (frames 0..7)
    Note over L: local_frames_behind > 0:<br/>player 2 is playing
    L--xS: leaves, no input sent
    Note over S: disconnect event,<br/>plays to frame 120
    S->>R: result: frame, checksum,<br/>reference_checksum
```

Harness details:

- Player 1 waits for `ggpo_get_network_stats` to report
  `local_frames_behind > 0` before leaving: a first sync packet lost before
  the other socket is bound is retried after up to 2000 ms, and leaving on a
  fixed delay made the `goodbye` case fail intermittently.
- `stay` and `drop` install a diagnostic handler that prints the assertion
  and returns non-zero, so on Windows the unfixed code exits instead of
  waiting on a message box. The handler is 1.1.0 API, so these roles exist
  only in the app peer build; the plain peer smoke stays on the frozen ABI.
- `run_pair` gains `check_states=False` for runs where one peer leaves
  early; its default checks are unchanged.

### Sync unit case

[`sync_contract_test.cpp`](../../../tests/unit/sync_contract_test.cpp) adds a
case: two players, local input only, until the barrier rejects input at
`MAX_PREDICTION_FRAMES`; then the remote queue is marked disconnected at -1
and `AdjustSimulation(0)` runs. It checks one load, every frame replayed, the
frame count restored, and the state equal to a reference with the remote
input zero from frame 0. It guards the two facts the fix relies on (frame 0
is still saved at the barrier, and the replay is equivalent), so it passes
on `master` too.

### Changes from the first draft

| First draft | Now | Why |
| --- | --- | --- |
| A new case in `peer_runner_negative.py` | The `no-input-disconnect` embedder contract | The negative runner proves the harness rejects broken runs; the embedder contracts are the place for `master-failure` → `pass` reproductions ([Testing.md](../../architecture/Testing.md#embedder-contracts)) |
| `ggpo_disconnect_player` in the smoke peer | The contract's `disconnect-player` case | Same check, one harness |
| A three-player variant | Its own change, [D2](PRD.md#decisions) | The peer fixture is two-player only; every path ends in the clamped `DisconnectPlayerQueue` |

## Rollout

| Milestone | Depends | Deliverable |
| --- | --- | --- |
| M0 | — | The contract registered as `master-failure`, reproducing the crash (the second commit of #43) |
| M1 | M0 | The fix; the contract switched to `pass`; docs |
| M2 | M1 | Listed in the 1.1.0 upgrade notes; Frame Perfect drops `--known-crash` when it moves to 1.1.0 |

```mermaid
flowchart LR
    M0["M0: reproduce"] --> M1["M1: fix"]
    M1 --> M2["M2: release 1.1.0"]
    M2 --> FP["Frame Perfect<br/>migration"]
```

## Risks

- A queue could be disconnected while the ring no longer holds frame 0 (more
  than `MAX_PREDICTION_FRAMES + 2` frames simulated with nothing from it).
  The prediction barrier prevents that; the `sync_contract` case checks that
  the barrier stops at `MAX_PREDICTION_FRAMES` and that frame 0 loads.
- The fix changes only rollback targets below 0; every other disconnect
  keeps its current target, which `close-notice` and the peer contracts
  cover.
