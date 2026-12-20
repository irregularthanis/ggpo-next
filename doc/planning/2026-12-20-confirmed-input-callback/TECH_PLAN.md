# Confirmed input delivery

Status: Draft · [PRD](PRD.md) · [PROGRESS](PROGRESS.md)

## Contents

- [Data flow](#data-flow)
- [API](#api)
- [Recovery](#recovery)
- [Decisions](#decisions)

## Data flow

```mermaid
flowchart LR
  A[Peer poll] --> B[Confirmed frame frontier]
  B --> C[Optional callback]
  C --> D[Copy into bounded application history]
  B --> E[Discard old inputs as before]
  D --> F[Replay from portable checkpoint]
  F --> G[Independent reader cursors]
```

## API

Before, applications used the built-in spectator endpoint during setup.

```cpp
ggpo_add_player(session, &spectator, &handle);
```

After, applications can register an input listener during setup and add readers later.

```cpp
ggpo_set_confirmed_input_callback(session, on_confirmed, &history);
```

[Peer2PeerBackend](../../../src/lib/ggpo/backends/p2p.cpp) owns a callback, context
and cursor. A bounded stack copy per delivered frame expires on return. The disabled path
skips the loop. No public struct size, wire message, native spectator cursor or ACK changes.

## Recovery

The [example](../../../tests/smoke/confirmed_input.cpp) models two players with
16-bit inputs, a bounded recording and a big-endian frame/state checkpoint. Each
viewer can replay at most four frames per tick. If its gap exceeds 128 frames it
waits for a confirmed state. Production code must authenticate its stream, encode
inputs explicitly and replace expired history with a new snapshot. Timed simulation
work excludes viewer replay. No application-specific serialization enters the SDK.

## Decisions

| Question | Recommendation | Decision |
| --- | --- | --- |
| Callback lifetime | Register before sync completes. Keep context alive through close. | Maintainer review |
