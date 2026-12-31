# Synchronization and rollback

## Contents

- [State model](#state-model)
- [Input lifecycle](#input-lifecycle)
  - [Frame delay](#frame-delay)
- [Prediction](#prediction)
- [Saved-state ring](#saved-state-ring)
- [Rollback mechanics](#rollback-mechanics)
- [Disconnecting a player](#disconnecting-a-player)
- [Confirmed frames](#confirmed-frames)
- [Determinism contract](#determinism-contract)

## State model

GGPO separates three kinds of state:

| State | Owner | Representation | Source |
| --- | --- | --- | --- |
| Game simulation | Application | Opaque serialized buffers supplied through callbacks | [`GGPOSessionCallbacks`](../../src/include/ggponet.h) |
| Per-player input history | GGPO | `InputQueue` ring plus current prediction | [`input_queue.h`](../../src/lib/ggpo/input_queue.h) |
| Session/network state | GGPO | Backend, protocol endpoints, connect status, timers, and queues | [`p2p.h`](../../src/lib/ggpo/backends/p2p.h), [`udp_proto.h`](../../src/lib/ggpo/network/udp_proto.h) |

Saved game-state buffers are local rollback checkpoints. They are not transmitted
to peers by the current protocol.

## Input lifecycle

```mermaid
flowchart LR
    Device["Local<br/>controls"]
    Submit["AddLocal<br/>Input"]
    LocalQueue["Local<br/>InputQueue<br/>confirmed<br/>input"]
    Network["UDP input<br/>message"]
    RemoteQueue["Remote<br/>InputQueue<br/>confirmed or<br/>predicted"]
    Sync["Synchronize<br/>Inputs"]
    Composite["All players'<br/>inputs for<br/>current frame"]
    Game["Deterministic<br/>frame step"]

    Device --> Submit --> LocalQueue
    Submit --> Network
    Network --> RemoteQueue
    LocalQueue --> Sync
    RemoteQueue --> Sync
    Sync --> Composite --> Game
```

`GameInput` stores a frame number, byte count, and fixed-size input bytes in
[`game_input.h`](../../src/lib/ggpo/game_input.h). One `InputQueue` is created per
player by [`Sync::CreateQueues`](../../src/lib/ggpo/sync.cpp).

### Frame delay

A local player's queue stores input `frame_delay` frames later than the frame
it was submitted for ([`InputQueue::AdvanceQueueHead`](../../src/lib/ggpo/input_queue.cpp)).
When the delay changes mid-session, the next input fills or skips the gap:

| Change | What the queue does | What the peers get |
| --- | --- | --- |
| Raised by `n` | Repeats the last stored input for the `n` frames in between, then stores the new one | The `n` padding frames, then the new input, in frame order (since 1.1.0; 1.0.0 sent only the new input, so a peer could stop in an assertion or desynchronize) |
| Lowered | Drops submitted input until its delayed frame passes the last stored one | Nothing for the dropped frames; each frame is still sent once |

A delay applies only to players added as local, and is at most the session's
maximum ([`ggpo_set_max_frame_delay`](API.md#ggpo_set_max_frame_delay), at
most `GGPO_MAX_FRAME_DELAY`, 60 frames).

## Prediction

When a requested remote frame has not arrived, [`InputQueue::GetInput`](../../src/lib/ggpo/input_queue.cpp)
reuses the last known input as a prediction. When the actual input arrives,
[`InputQueue::AddInput`](../../src/lib/ggpo/input_queue.cpp) compares it with the
prediction and records the first incorrect frame.

```text
Known remote input: frame 40 = LEFT
Missing input:      frame 41 → predict LEFT
Missing input:      frame 42 → predict LEFT
Arriving input:     frame 41 = RIGHT
Result:             first incorrect frame = 41
```

Prediction is capped by `MAX_PREDICTION_FRAMES`, currently eight in
[`sync.h`](../../src/lib/ggpo/sync.h). [`Sync::AddLocalInput`](../../src/lib/ggpo/sync.cpp)
rejects further advancement when the simulation reaches this barrier.

## Saved-state ring

`Sync` keeps `MAX_PREDICTION_FRAMES + 2` saved-frame slots. Each slot contains:

- the application-owned serialized buffer;
- buffer length;
- simulation frame number;
- optional application checksum.

[`Sync::SaveCurrentFrame`](../../src/lib/ggpo/sync.cpp) frees the slot's previous
buffer, invokes `save_game_state`, and advances the ring head. The initial state
is saved when the first local input is accepted; subsequent states are saved by
[`Sync::IncrementFrame`](../../src/lib/ggpo/sync.cpp).

## Rollback mechanics

```mermaid
sequenceDiagram
    participant Queue as Input<br/>queues
    participant Sync as Sync
    participant Host as Game<br/>callbacks

    Queue-->>Sync: earliest<br/>incorrect<br/>frame N
    Sync->>Sync: find<br/>checkpoint N
    Sync->>Host: load_game_<br/>state<br/>(checkpoint N)
    Sync->>Queue: reset<br/>predictions<br/>at N
    loop N through previous<br/>current frame - 1
        Sync->>Host: advance_<br/>frame(0)
        Host->>Sync: synchronize<br/>input and<br/>advance frame
        Host->>Sync: ggpo_<br/>advance_<br/>frame()
    end
    Sync->>Sync: leave rollback<br/>mode
```

The callback recursively re-enters the normal synchronization API. During this
period [`Peer2PeerBackend::AddLocalInput`](../../src/lib/ggpo/backends/p2p.cpp)
rejects new device input with `GGPO_ERRORCODE_IN_ROLLBACK`.

## Disconnecting a player

[`Peer2PeerBackend::DisconnectPlayerQueue`](../../src/lib/ggpo/backends/p2p.cpp)
marks the queue disconnected at its last received frame, so `Sync` zeroes that
player's inputs after it and sets its bit in the disconnect flags. If frames
past that point were already simulated on prediction, it rolls back and
re-simulates them. Three paths reach it: the disconnect timeout or a goodbye
from the peer, `ggpo_disconnect_player`, and the confirmed-frame scan in
`Poll2Players` and `PollNPlayers` when another peer reports the disconnect.

A player that is disconnected before any of its input arrived has a last
received frame of -1, which is never saved. Since 1.1.0 the rollback starts
at frame 0 instead, which is always saved and still in the ring: with
nothing from that player, the prediction barrier stops the session after
`MAX_PREDICTION_FRAMES` frames. The queue keeps -1 as its last frame, so the
player's inputs are disconnected from frame 0. Up to 1.0.0 the backend
asked for frame -1 and the process stopped in the
[`Sync::FindSavedFrameIndex`](../../src/lib/ggpo/sync.cpp) assertion (#43).

```mermaid
flowchart LR
    D["Player disconnected,<br/>last frame = syncto"] --> C{"syncto < 0?"}
    C -- "yes (no input<br/>ever arrived)" --> Z["seek to frame 0"]
    C -- no --> S["seek to syncto"]
    Z --> R{"seek < current<br/>frame?"}
    S --> R
    R -- yes --> A["Sync::AdjustSimulation:<br/>load, replay"]
    R -- no --> E["DISCONNECTED_FROM_PEER"]
    A --> E
```

## Confirmed frames

Unreleased. With an optional listener, `Peer2PeerBackend::DoPoll` reads
`Sync::GetConfirmedInputs` before discarding history. Its independent cursor emits each
confirmed frame once, including after a rollback. With no listener it skips the copy.
This path introduces no spectator endpoints, ACK dependencies or new packets. The
application must distinguish input confirmation from completion of simulation.

The peer backend calculates a minimum frame confirmed by all connected peers in
[`Poll2Players`](../../src/lib/ggpo/backends/p2p.cpp) or
[`PollNPlayers`](../../src/lib/ggpo/backends/p2p.cpp). It passes that value to
[`Sync::SetLastConfirmedFrame`](../../src/lib/ggpo/sync.cpp), which discards older
input history. Confirmed composite inputs are also forwarded to spectators.

## Determinism contract

For rollback correctness, the application must ensure:

- identical state and inputs produce identical next state;
- every simulation-affecting value is serialized;
- one callback invocation advances exactly one fixed simulation frame;
- replay can run without rendering or sampling fresh device input;
- random-generator and timing state are part of the deterministic state;
- saved buffers remain valid until GGPO calls `free_buffer`.

The [Developer Guide](../DeveloperGuide.md) expands these requirements, while
[`SyncTestBackend`](../../src/lib/ggpo/backends/synctest.cpp) provides the built-in
determinism check. Since 1.1.0 a mismatch goes to the
[diagnostic handler](API.md#ggpo_set_diagnostic_handler), is counted by
[`ggpo_get_synctest_result`](API.md#ggpo_get_synctest_result), and the
session continues; its per-frame logs are opt-in through
[`ggpo_set_synctest_logging`](API.md#ggpo_set_synctest_logging).
