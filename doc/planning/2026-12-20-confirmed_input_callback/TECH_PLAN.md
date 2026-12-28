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

The local integration onto [1.1.0](https://github.com/irregularthanis/ggpo-next/releases/tag/v1.1.0)
uses `sizeof(GameInput().bits)` for each player's limit and allocates at most
`GGPO_MAX_PLAYERS * sizeof(GameInput().bits)` bytes (72) on the stack. The first
draft used `GAMEINPUT_MAX_BYTES` (9), rejecting valid 10–18 byte inputs. The
[boundary contract](../../../tests/unit/confirmed_input_limits_test.cpp) checks
1, 9, 10 and 18 bytes with 1, 2 and 4 players, delays 0 and 3, exact bytes,
future confirmed frames, order and no duplicate delivery. Existing loopback
assertions remain unchanged. The boundary target explicitly requests C++11, including Android toolchains whose default is C++98. This adds no wire message or public layout change.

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
