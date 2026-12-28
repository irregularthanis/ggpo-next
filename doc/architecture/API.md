# Public API reference

## Contents

- [Header and linkage](#header-and-linkage)
- [Language and ABI contract](#language-and-abi-contract)
- [Integration lifecycle](#integration-lifecycle)
- [Core types](#core-types)
- [Required callbacks](#required-callbacks)
- [Session constructors](#session-constructors)
- [Frame and player operations](#frame-and-player-operations)
- [Connection controls and statistics](#connection-controls-and-statistics)
- [Function reference](#function-reference)
- [Events](#events)
- [Errors](#errors)
- [Minimal frame-loop example](#minimal-frame-loop-example)

## Header and linkage

The complete public declaration is [`src/include/ggponet.h`](../../src/include/ggponet.h),
implemented by [`src/lib/ggpo/main.cpp`](../../src/lib/ggpo/main.cpp). Include it
from C11 or C++98 and link `GGPO::GGPO` from the installed CMake package. Both
language paths resolve the same C-linkage exports, and the same API is
available from the shared and the static library; see
[Link GGPO into an application](../DeveloperGuide.md#link-ggpo-into-an-application).

This page is the reference generated from the source. The
[Developer Guide](../DeveloperGuide.md) covers installation, linking per
platform, and integration guidance, using the same names as the header.

## Language and ABI contract

`GGPO_API` controls DLL import/export visibility. On Windows, consumers of
`GGPO.dll` must define `GGPO_SHARED_LIB` (the `GGPO::shared` CMake target does
this); consumers of `libGGPO.lib` must not. `GGPO_CALL` expands to
`__cdecl` on Windows and to the platform's default C convention elsewhere; it
decorates both exported functions and application callback slots. C includes
`<stdbool.h>`, while C++ continues to use its built-in `bool`.

The [installed-consumer fixtures](../../tests/consumer) compile and link C11 and
C++98 programs using only the installed header and library. The frozen
[Windows ABI fixtures](../../tests/baseline/windows/README.md) separately guard
exports, public layouts, enum values, and callback offsets.

Versioning follows these rules:

- patch releases may change implementation but not the public ABI;
- minor releases may add declarations while retaining old source and binary
  compatibility;
- ABI-breaking declarations, layouts, or calling conventions require an
  explicit major version and separately named compatibility proposal;
- static consumers must rebuild, but still retain source compatibility; and
- wire-protocol compatibility is a separate contract and is not implied by the
  library version alone.

New platform packages must expose this same C declaration surface. They may
change how visibility is expressed internally, but cannot silently change
names, signatures, callback order, or public data layout.

## Integration lifecycle

```mermaid
flowchart TD
    Callbacks["Populate<br/>all callbacks"]
    Start["Start P2P,<br/>spectator,<br/>or SyncTest<br/>session"]
    Players["Add every<br/>player"]
    Loop["Submit input,<br/>synchronize,<br/>advance, idle"]
    Events["Handle<br/>asynchronous<br/>events"]
    Close["Close session"]

    Callbacks --> Start --> Players --> Loop
    Loop --> Events --> Loop
    Loop --> Close
```

## Core types

| Type | Meaning | Important fields |
| --- | --- | --- |
| `GGPOSession` | Opaque handle to one backend instance | Passed to every session operation |
| `GGPOPlayerHandle` | Session-local player identifier | Returned by `ggpo_add_player()` |
| `GGPOPlayerType` | Local, remote, or spectator classification | `GGPO_PLAYERTYPE_*` |
| `GGPOPlayer` | Player description supplied during setup | `size`, `type`, `player_num`, remote address/port |
| `GGPOSessionCallbacks` | Required application integration hooks | Save, load, advance, event, logging, allocation lifecycle |
| `GGPOEvent` | Asynchronous connection/time-sync notification | `code` plus event-specific union |
| `GGPONetworkStats` | Per-peer network and frame-advantage snapshot | queue lengths, ping, bandwidth, frame offsets |
| `GGPOErrorCode` | Result of API operations | Success, invalid state, prediction barrier, disconnect, unsupported operation |
| `GGPOLocalEndpoint` | Legacy public value type; currently unused by the exported API | `player_num` |
| `GGPODiagnosticKind` | What a diagnostic reports (since 1.1.0) | `GGPO_DIAGNOSTIC_ASSERTION`, `_SEND_FAILED`, `_RECEIVE_FAILED`, `_SYNCTEST_MISMATCH` |
| `GGPODiagnostic` | One diagnostic passed to the handler (since 1.1.0) | `kind`, `message` (valid only during the call) |
| `GGPODiagnosticHandler` | Process-wide diagnostic callback (since 1.1.0) | Returns non-zero to skip the default UI |
| `GGPOSyncTestResult` | SyncTest outcome so far (since 1.1.0) | `mismatches`, `first_mismatch_frame` (`-1` if none) |

Constants in the header currently allow four players, eight speculative frames,
32 spectators and a frame delay of up to 60 frames.

### Constants and handles

| Declaration | Value | Meaning |
| --- | ---: | --- |
| `GGPO_MAX_PLAYERS` | `4` | Maximum participating player slots supported by the public contract |
| `GGPO_MAX_PREDICTION_FRAMES` | `8` | Public upper bound associated with speculative execution |
| `GGPO_MAX_SPECTATORS` | `32` | Maximum spectator endpoints accepted by a P2P host |
| `GGPO_SPECTATOR_INPUT_INTERVAL` | `4` | Legacy public spectator interval constant |
| `GGPO_INVALID_HANDLE` | `-1` | Sentinel for an unassigned `GGPOPlayerHandle` |
| `GGPO_MAX_APP_MESSAGE_BYTES` | `640` | Largest [application message](#application-messages) payload (since 1.1.0) |
| `GGPO_MAX_FRAME_DELAY` | `60` | Largest maximum [`ggpo_set_max_frame_delay`](#ggpo_set_max_frame_delay) accepts, and the highest first input frame taken from a peer (since 1.1.0) |
| `GGPO_DEFAULT_MAX_FRAME_DELAY` | `30` | A session's maximum frame delay until `ggpo_set_max_frame_delay` changes it (since 1.1.0) |

`GGPOSession` is intentionally opaque: applications own only the pointer and
must not inspect, allocate, copy, or free its storage. `GGPOPlayerHandle` is an
integer meaningful only within the session that returned it.

### `GGPOPlayer`

| Field | Required value |
| --- | --- |
| `size` | `sizeof(GGPOPlayer)`; retained as part of the public ABI even though current registration does not inspect it |
| `type` | `LOCAL`, `REMOTE`, or `SPECTATOR` |
| `player_num` | One-based participating slot from `1` through the session player count |
| `u.remote.ip_address` | Null-terminated numeric IPv4 address on every platform; storage is 32 bytes. Anything else (a host name, IPv6) fails an assertion and ends the process |
| `u.remote.port` | Remote peer or spectator UDP port in host byte order |

The `u.local` union member carries no application data. In C it contains a
reserved byte because standard C forbids empty structures; the C++ declaration
retains the frozen empty-member layout.

### `GGPONetworkStats`

| Field | Unit | Interpretation |
| --- | --- | --- |
| `network.send_queue_len` | input frames | Local input frames sent but not yet acknowledged |
| `network.recv_queue_len` | — | Reserved; always `0` (never implemented) |
| `network.ping` | milliseconds | Estimated round-trip latency, including polling cadence |
| `network.kbps_sent` | KiB/second | Estimated outgoing bandwidth to the selected peer, including UDP headers |
| `timesync.local_frames_behind` | frames | Estimated local lag relative to the remote simulation |
| `timesync.remote_frames_behind` | frames | Estimated remote lag relative to the local simulation |

## Required callbacks

Every callback slot must be populated before creating a session.

| Callback | Called when | Application contract |
| --- | --- | --- |
| `begin_game` | Backend construction | Deprecated; return success |
| `save_game_state` | GGPO creates a rollback checkpoint | Allocate and return the complete deterministic state, length, and optional checksum |
| `load_game_state` | GGPO restores a checkpoint | Replace current deterministic state from the supplied bytes |
| `log_game_state` | SyncTest writes mismatch evidence, only after [`ggpo_set_synctest_logging`](#ggpo_set_synctest_logging) (since 1.1.0) | Produce a human-readable representation of a saved state |
| `free_buffer` | A checkpoint slot is reused or destroyed | Release exactly the allocation returned by `save_game_state`; tolerate a null pointer because current teardown visits every slot |
| `advance_frame` | Rollback replay requires one frame | Obtain synchronized inputs, advance exactly one simulation frame, and notify GGPO |
| `on_event` | Session or peer state changes | Update host state without mutating GGPO internals |

Callback arguments are borrowed for the duration of the call unless the
specific contract transfers ownership. The callback table itself is copied
into the backend during construction; the functions and any application state
they access must remain available until the session closes.

### `begin_game`

```c
bool GGPO_CALL begin_game(const char *game);
```

Receives the diagnostic game name during backend construction. This callback is
deprecated but mandatory. Return `true`; the current backends do not branch on
its result. Do not start frame execution from this callback.

### `save_game_state`

```c
bool GGPO_CALL save_game_state(
    unsigned char **buffer,
    int *len,
    int *checksum,
    int frame);
```

Allocate `*buffer`, serialize all deterministic simulation state into it, set
`*len`, and set a stable checksum in `*checksum`. `frame` identifies the state
being captured. GGPO owns the returned allocation until it passes that same
pointer to `free_buffer`. Return `true` only after all outputs are valid.

GGPO does not act on the result, as in 1.0.0: a `false` return is neither
reported nor retried. A save that leaves `*buffer` null or `*len` zero stops
the session at an assertion the next time GGPO loads that frame. Since 1.1.0
SyncTest keeps an empty copy of such a save instead of copying from the null
pointer, so a frame it never loads goes on; 1.0.0 crashed there.

The checksum is the SyncTest comparison oracle; it must depend on deterministic
state, not pointer values, padding with indeterminate bytes, rendering state,
wall-clock time, or other process-local data.

### `load_game_state`

```c
bool GGPO_CALL load_game_state(unsigned char *buffer, int len);
```

Replace current deterministic state with the exact checkpoint in the borrowed
`buffer`. Validate the expected length before reading it. Do not retain or free
the pointer. Return `true` after the state has been completely restored.

GGPO does not act on the result, as in 1.0.0: after a `false` return the
rollback continues from whatever state the callback left, so a game that can
fail here should stop the session itself (for example with
`ggpo_close_session`).

### `log_game_state`

```c
bool GGPO_CALL log_game_state(
    char *filename,
    unsigned char *buffer,
    int len);
```

Write a human-readable description of the supplied checkpoint for SyncTest
mismatch diagnosis. `filename` names the requested output. The buffer is
borrowed and may describe either the original or replayed state. Logging must
not mutate simulation state. Return `true` on successful diagnostic output.

### `free_buffer`

```c
void GGPO_CALL free_buffer(void *buffer);
```

Release an allocation previously returned by `save_game_state`. Use the same
allocator family used to create it. The current saved-state teardown can visit
empty slots, so implementations should safely tolerate null.

### `advance_frame`

```c
bool GGPO_CALL advance_frame(int flags);
```

Replay exactly one deterministic simulation frame during rollback:

1. call `ggpo_synchronize_input()` for corrected historical inputs;
2. update deterministic game state once; and
3. call `ggpo_advance_frame()` once.

Do not poll devices, submit fresh local input, render, or emit irreversible
presentation effects. `flags` is reserved and currently ignored. Return `true`
after the frame completes; current backends do not use the Boolean to recover
from a failed replay.

### `on_event`

```c
bool GGPO_CALL on_event(GGPOEvent *event);
```

Receives a borrowed event object synchronously from backend processing. Copy
any information needed after the callback returns. It is safe to update
application connection/presentation state, but the callback must not retain the
pointer or modify GGPO internals. Return `true`; current event dispatch does not
branch on the Boolean result.

The sample implementations are in
[`src/apps/vectorwar/vectorwar.cpp`](../../src/apps/vectorwar/vectorwar.cpp).

### Vector War: save and restore rollback state

Vector War treats `GameState gs` as its complete deterministic state. Its
[`save` and `load` callbacks](../../src/apps/vectorwar/vectorwar.cpp#L146-L172)
copy that value to and from GGPO-owned checkpoints (simplified: the sample
also counts saves and loads for its tests):

```cpp
bool GGPO_CALL
vw_load_game_state_callback(unsigned char *buffer, int len)
{
   memcpy(&gs, buffer, len);
   return true;
}

bool GGPO_CALL
vw_save_game_state_callback(unsigned char **buffer, int *len,
                            int *checksum, int)
{
   *len = sizeof(gs);
   *buffer = (unsigned char *)malloc(*len);
   if (!*buffer) {
      return false;
   }
   memcpy(*buffer, &gs, *len);
   *checksum = fletcher32_checksum((short *)*buffer, *len / 2);
   return true;
}
```

The matching [`free_buffer` callback](../../src/apps/vectorwar/vectorwar.cpp#L221-L225)
releases the allocation after GGPO no longer needs that checkpoint.

## Session constructors

| Function | Backend | Use |
| --- | --- | --- |
| `ggpo_start_session()` | `Peer2PeerBackend` | Participating peer with local and remote players |
| `ggpo_start_spectating()` | `SpectatorBackend` | Read-only receiver of confirmed inputs from a host peer |
| `ggpo_start_synctest()` | `SyncTestBackend` | Local deterministic replay verification |
| `ggpo_close_session()` | All | Destroy the backend and release session resources |

Each start function returns a new handle through `GGPOSession**`. A session has a
fixed player count and input size.

### Vector War: configure and start a session

[`VectorWar_Init()`](../../src/apps/vectorwar/vectorwar.cpp#L234-L299) binds
application callbacks, creates the P2P session, and registers each participant:

```cpp
GGPOSessionCallbacks cb = { 0 };
cb.begin_game      = vw_begin_game_callback;
cb.advance_frame   = vw_advance_frame_callback;
cb.load_game_state = vw_load_game_state_callback;
cb.save_game_state = vw_save_game_state_callback;
cb.free_buffer     = vw_free_buffer;
cb.on_event        = vw_on_event_callback;
cb.log_game_state  = vw_log_game_state;

result = ggpo_start_session(&ggpo, &cb, "vectorwar",
                            num_players, sizeof(int), localport);

for (int i = 0; i < num_players + num_spectators; i++) {
   GGPOPlayerHandle handle;
   result = ggpo_add_player(ggpo, players + i, &handle);
}
```

The sample selects `ggpo_start_synctest()` at compile time when `SYNC_TEST` is
defined. Its [spectator initializer](../../src/apps/vectorwar/vectorwar.cpp#L306-L340)
uses the same callbacks with `ggpo_start_spectating()`.

## Frame and player operations

| Function | Phase | Result |
| --- | --- | --- |
| `ggpo_add_player()` | Setup | Registers one local, remote, or spectator participant and returns its handle |
| `ggpo_set_confirmed_input_callback()` | Peer setup | Optional ordered composite input copy for an application stream |
| `ggpo_set_frame_delay()` | Setup; may be raised at runtime (since 1.1.0) | Delays a local player's input by the requested frame count |
| `ggpo_set_max_frame_delay()` | Setup or runtime (since 1.1.0) | Sets the largest delay `ggpo_set_frame_delay()` accepts |
| `ggpo_add_local_input()` | Start of each frame | Queues and transmits one local player's raw input bytes |
| `ggpo_synchronize_input()` | Before simulation step | Returns one input value per player, confirmed or predicted |
| `ggpo_advance_frame()` | After one simulation step | Advances GGPO's frame, saves state, and polls the backend |
| `ggpo_idle()` | Regularly, usually once per frame | Gives the backend time to poll network and rollback work |
| `ggpo_disconnect_player()` | Runtime | Marks a remote participant disconnected at a synchronized frame |

### Vector War: normal and rollback frames

The normal [`VectorWar_RunFrame()` path](../../src/apps/vectorwar/vectorwar.cpp#L430-L457)
reads the local input through the platform host (keyboard, gamepad or touch), submits it, obtains the synchronized input set,
and advances only when both API calls succeed:

```cpp
int input = host ? host->ReadLocalInput(gs._framenumber) : 0;
result = ggpo_add_local_input(ggpo, ngs.local_player_handle,
                              &input, sizeof(input));

if (GGPO_SUCCEEDED(result)) {
   result = ggpo_synchronize_input(ggpo, (void *)inputs,
                                   sizeof(int) * MAX_SHIPS,
                                   &disconnect_flags);
   if (GGPO_SUCCEEDED(result)) {
      VectorWar_AdvanceFrame(inputs, disconnect_flags);
   }
}
VectorWar_DrawCurrentFrame();
```

During rollback, GGPO instead invokes
[`vw_advance_frame_callback()`](../../src/apps/vectorwar/vectorwar.cpp#L127-L139).
It reuses corrected historical inputs without reading devices or drawing:

```cpp
bool GGPO_CALL
vw_advance_frame_callback(int)
{
   int inputs[MAX_SHIPS] = { 0 };
   int disconnect_flags;

   ggpo_synchronize_input(ggpo, (void *)inputs,
                          sizeof(int) * MAX_SHIPS, &disconnect_flags);
   VectorWar_AdvanceFrame(inputs, disconnect_flags);
   return true;
}
```

Both paths converge on
[`VectorWar_AdvanceFrame()`](../../src/apps/vectorwar/vectorwar.cpp#L391-L422),
which updates `GameState` and then calls `ggpo_advance_frame()`.

## Connection controls and statistics

| Function | Purpose |
| --- | --- |
| `ggpo_set_disconnect_timeout()` | Set time without packets before final disconnect; zero disables it and the interruption events |
| `ggpo_set_disconnect_notify_start()` | Set time without packets before interruption notification |
| `ggpo_get_network_stats()` | Read queue lengths, ping, throughput, and frame advantage for a remote player |
| `ggpo_log()` / `ggpo_logv()` | Write through the session/backend logging path |
| `ggpo_set_diagnostic_handler()` | Receive assertions, network failures and SyncTest mismatches in the game (since 1.1.0) |
| `ggpo_get_synctest_result()` / `ggpo_set_synctest_logging()` | Read a SyncTest session's mismatch count; opt in to its log files (since 1.1.0) |
| `ggpo_enable_app_messages()` / `ggpo_send_app_message()` / `ggpo_poll_app_message()` | Exchange small game-defined messages with remote players, outside the inputs (since 1.1.0) |

## Function reference

All functions are declared in
[`ggponet.h`](../../src/include/ggponet.h#L333-L785) and, unless stated
otherwise, implemented by the C entry points in
[`main.cpp`](../../src/lib/ggpo/main.cpp). A `GGPOSession *` must refer to a
live session returned by one of the three constructors. Passing a null session
to an error-code function returns `GGPO_ERRORCODE_INVALID_SESSION`; the
constructors require valid output and callback pointers.

### Session construction and teardown

#### `ggpo_start_session`

```c
GGPOErrorCode ggpo_start_session(
    GGPOSession **session,
    GGPOSessionCallbacks *callbacks,
    const char *game,
    int num_players,
    int input_size,
    unsigned short local_port);
```

Creates a peer-to-peer session and binds its UDP socket. The player count and
input byte size become fixed properties of the session.

| Parameter | Direction | Contract |
| --- | --- | --- |
| `session` | out | Receives the opaque session handle; must remain valid until `ggpo_close_session()` |
| `callbacks` | in | All seven callback fields must be populated and remain callable for the session lifetime |
| `game` | in | Diagnostic name passed to `begin_game`; not part of synchronization |
| `num_players` | in | Number of participating players, from 1 through `GGPO_MAX_PLAYERS` |
| `input_size` | in | Exact byte size submitted for each local player every frame: 1 to 18 bytes (since 1.1.0) |
| `local_port` | in | Local UDP port on which this peer listens |

**Returns:** `GGPO_OK` after construction. Since 1.1.0 an `input_size` outside
1 to 18 bytes, or a `num_players` outside 1 to `GGPO_MAX_PLAYERS`, returns
`GGPO_ERRORCODE_INVALID_REQUEST` and sets `*session` to `NULL`; 1.0.0 accepted it and failed an assertion, or overran its input
buffer, later. GGPO keeps each input in an 18-byte buffer
(`GAMEINPUT_MAX_BYTES × GAMEINPUT_MAX_PLAYERS`). It does not convert invalid pointers, allocation failures, or socket setup
failures into documented error codes, so callers must provide valid arguments
and treat construction failures as outside the recoverable API contract.

Source: [`ggpo_start_session()`](../../src/lib/ggpo/main.cpp#L40-L59).

#### `ggpo_start_synctest`

```c
GGPOErrorCode ggpo_start_synctest(
    GGPOSession **session,
    GGPOSessionCallbacks *callbacks,
    char *game,
    int num_players,
    int input_size,
    int frames);
```

Creates a local deterministic-verification backend. It saves execution, rewinds
after `frames`, replays through `advance_frame`, and compares the application
checksums returned by `save_game_state`.

| Parameter | Direction | Contract |
| --- | --- | --- |
| `session` | out | Receives the SyncTest session |
| `callbacks` | in | Same complete callback table required by P2P |
| `game` | in | Diagnostic name passed to `begin_game`; not part of synchronization |
| `num_players` | in | Number of input slots in the local simulation, 1 to `GGPO_MAX_PLAYERS` (since 1.1.0) |
| `input_size` | in | Per-player input size used by the application calls; `input_size × num_players` at most 18 bytes (since 1.1.0) |
| `frames` | in | Replay/check distance, `1` to `9` (10 saved states are kept; enforced since 1.1.0); `1` gives the earliest mismatch detection |

**Returns:** `GGPO_OK` after construction, or, since 1.1.0,
`GGPO_ERRORCODE_INVALID_REQUEST` with `*session` set to `NULL` when
`input_size × num_players` exceeds 18 bytes (SyncTest keeps every player's
input in one buffer), `num_players` is outside 1 to `GGPO_MAX_PLAYERS`, or
`frames` is outside 1 to 9. 1.0.0 accepted a distance of 10 or more, which
needs more saved states than SyncTest keeps. `ggpo_add_local_input` likewise rejects an input that
would end past it. A mismatch is not a later
`GGPOErrorCode`: it is reported as `GGPO_DIAGNOSTIC_SYNCTEST_MISMATCH` (the
default UI unless a [diagnostic handler](#ggpo_set_diagnostic_handler)
suppresses it), counted by [`ggpo_get_synctest_result`](#ggpo_get_synctest_result),
and the session continues. Per-frame log files under `synclogs/` are off by
default since 1.1.0; [`ggpo_set_synctest_logging`](#ggpo_set_synctest_logging)
turns them on. In 1.0.0, as in the original GGPO, every SyncTest session wrote
two files per frame.

Source: [`ggpo_start_synctest()`](../../src/lib/ggpo/main.cpp#L74-L90) and
[`SyncTestBackend::IncrementFrame()`](../../src/lib/ggpo/backends/synctest.cpp#L125-L188).

#### `ggpo_start_spectating`

```c
GGPOErrorCode ggpo_start_spectating(
    GGPOSession **session,
    GGPOSessionCallbacks *callbacks,
    const char *game,
    int num_players,
    int input_size,
    unsigned short local_port,
    char *host_ip,
    unsigned short host_port);
```

Creates a non-participating session that receives confirmed input frames from a
host and advances the same deterministic simulation locally.

| Parameter | Direction | Contract |
| --- | --- | --- |
| `session` | out | Receives the spectator session |
| `callbacks` | in | Application callbacks used to initialize, advance, and report events |
| `game` | in | Diagnostic name passed to `begin_game`; not part of synchronization |
| `num_players` | in | Number of players represented in every received input frame, 1 to `GGPO_MAX_PLAYERS` (since 1.1.0) |
| `input_size` | in | Bytes per player's input; `input_size × num_players` at most 18 bytes (since 1.1.0) |
| `local_port` | in | Local UDP listening port for this spectator |
| `host_ip` | in | Address of a participating peer serving spectator inputs |
| `host_port` | in | UDP port exposed by that host |

**Returns:** `GGPO_OK` after construction, or, since 1.1.0,
`GGPO_ERRORCODE_INVALID_REQUEST` with `*session` set to `NULL` when
`input_size × num_players` exceeds 18 bytes (a spectator receives every
player's input for a frame in one buffer) or `num_players` is outside 1 to
`GGPO_MAX_PLAYERS`. Connection progress and failure are
reported asynchronously through events and frame-operation results. Since
1.1.0 a spectator emits `GGPO_EVENTCODE_CONNECTION_INTERRUPTED` after 750 ms
without packets from the host and `GGPO_EVENTCODE_DISCONNECTED_FROM_PEER`
after 5000 ms, P2P's defaults; a spectator session cannot change them
(`ggpo_set_disconnect_timeout` returns `UNSUPPORTED`). In 1.0.0 it never
timed out.

Source: [`ggpo_start_spectating()`](../../src/lib/ggpo/main.cpp#L204-L226).

#### `ggpo_close_session`

```c
GGPOErrorCode ggpo_close_session(GGPOSession *session);
```

Destroys the selected backend and releases its owned networking and rollback
resources. The handle is invalid immediately after the call and must not be
reused.

Since 1.1.0, a P2P session first tells every running remote player that it is
leaving (see [Disconnect handling](Networking.md#disconnect-handling)), so
they emit `GGPO_EVENTCODE_DISCONNECTED_FROM_PEER` within a round trip instead
of after their disconnect timeout. Since 1.1.0 its running spectators are
told the same way. In 1.0.0, as in the original GGPO, closing sent nothing
and the other players waited for the timeout; spectators waited forever.

**Returns:** `GGPO_OK`, or `GGPO_ERRORCODE_INVALID_SESSION` for null. Close each
successfully created session exactly once.

Source: [`ggpo_close_session()`](../../src/lib/ggpo/main.cpp#L175-L184).

### Player registration and configuration

#### `ggpo_add_player`

```c
GGPOErrorCode ggpo_add_player(
    GGPOSession *session,
    GGPOPlayer *player,
    GGPOPlayerHandle *handle);
```

Registers one participant. Set `player->size = sizeof(GGPOPlayer)`, assign a
one-based `player_num`, and fill the remote address for remote players or
spectators. Store the returned handle; later calls use handles, not player
numbers. A P2P spectator gets no handle (`*handle` is not written); its events
carry `1000` + the spectator's zero-based index.

| Backend | Behavior |
| --- | --- |
| P2P | Registers local/remote input slots or a spectator endpoint; player handles equal `player_num` (one-based) |
| SyncTest | Registers a local test input slot; the handle is `player_num - 1` (zero-based), so do not reuse P2P handles |
| Spectator | Returns `GGPO_ERRORCODE_UNSUPPORTED` |

A spectator session (`ggpo_start_spectating`) has no player handles; its
connection events always report `player` `0`, meaning the host.

**Returns:** `GGPO_OK`; `INVALID_SESSION`; `PLAYER_OUT_OF_RANGE`; or, for P2P
spectators, `TOO_MANY_SPECTATORS` past `GGPO_MAX_SPECTATORS` (since 1.1.0 all
32 work; 1.0.0 failed an assertion at the 14th of a two-player session), and `INVALID_REQUEST` when added after initial
synchronization or, since 1.1.0, when `input_size × num_players` exceeds 18
bytes (a spectator receives every player's input for a frame in one buffer). The current implementation does not validate `player->size`.

Sources: [`Peer2PeerBackend::AddPlayer()`](../../src/lib/ggpo/backends/p2p.cpp#L352-L371)
and [`SyncTestBackend::AddPlayer()`](../../src/lib/ggpo/backends/synctest.cpp#L68-L76).

#### `ggpo_set_confirmed_input_callback`

```cpp
GGPOErrorCode ggpo_set_confirmed_input_callback(
    GGPOSession* session, GGPOConfirmedInputCallback callback, void* context);
```

Unreleased, additive since 1.0.0. Register or clear (null callback) before synchronization
finishes at frame zero. A null session returns `GGPO_ERRORCODE_INVALID_SESSION`.
Late replacement or invalid enabled dimensions return `GGPO_ERRORCODE_INVALID_REQUEST`.
Other backends return `GGPO_ERRORCODE_UNSUPPORTED`. Success returns `GGPO_OK`.
On the 1.1.0 integration base the enabled dimensions match peer sessions:
1–18 bytes per player and 1–4 players, at most 72 composite bytes. The first
draft accepted only 1–9 bytes per player. No existing layout or packet changes.

The callback receives the borrowed context, zero-based frame, borrowed concatenated
player inputs in player order, total byte count and disconnect bitmask. The application
owns the context through session close. Copy the bytes before returning. Do not block,
throw, retain the pointer or call GGPO from this callback. Multiple frames can arrive in
one poll. See [confirmed frames](Synchronization.md#confirmed-frames).

#### `ggpo_set_frame_delay`

```c
GGPOErrorCode ggpo_set_frame_delay(
    GGPOSession *session,
    GGPOPlayerHandle player,
    int frame_delay);
```

Delays a local player's submitted inputs by `frame_delay` simulation frames.
Usually called after registration, before the first frame. This is an
intentional latency/rollback tradeoff and does not change network latency.

The delay can also be raised during a session (since 1.1.0). The input queue
repeats the last input for the frames in between, and the peer backend sends
those padding frames to every remote player before the new input, so remote
peers receive every frame in order. In 1.0.0, as in the original GGPO, raising
it mid-session stopped the sender in an assertion or desynchronized the peers.

Lowering it mid-session is unchanged from the original GGPO: the input queue
drops that player's next local inputs until it catches up with the shorter
delay ([`InputQueue::AdvanceQueueHead()`](../../src/lib/ggpo/input_queue.cpp)).

Each frame of delay adds a frame of input latency. Since 1.1.0 the delay is
at most the session's maximum, `GGPO_DEFAULT_MAX_FRAME_DELAY` (30) unless
[`ggpo_set_max_frame_delay`](#ggpo_set_max_frame_delay) changes it; 1.0.0 took
any delay, and a large one failed an assertion in the input queue.
Frame Perfect keeps it from 0 to 4.

**Returns:** P2P returns `GGPO_OK`; `INVALID_PLAYER_HANDLE` for an
out-of-range handle and, since 1.1.0, for any player not added as local: a
remote player (1.0.0 accepted it and later failed an assertion) or a slot not
added yet; since 1.1.0 `INVALID_REQUEST` for a negative
delay (1.0.0 accepted it, which moves inputs to frames already played) or one
above the session's maximum; spectator and SyncTest sessions return
`UNSUPPORTED`; null returns `INVALID_SESSION`.

Source: [`Peer2PeerBackend::SetFrameDelay()`](../../src/lib/ggpo/backends/p2p.cpp#L700-L723).

#### `ggpo_set_max_frame_delay`

```c
GGPOErrorCode ggpo_set_max_frame_delay(
    GGPOSession *session,
    int max_frame_delay);
```

Since 1.1.0. Sets the largest delay `ggpo_set_frame_delay` accepts in this
session, from 0 to `GGPO_MAX_FRAME_DELAY` (60). A session starts at
`GGPO_DEFAULT_MAX_FRAME_DELAY` (30). It may be called at any time, but not
below a local player's current delay (only players added as local count).

Peers do not need to agree on it. A receiver checks a peer's first input
frame, which is that peer's delay, against the fixed `GGPO_MAX_FRAME_DELAY`,
so a peer on 1.0.0 with a delay above 60 cannot play with 1.1.0
([Networking](Networking.md#input-delivery-and-acknowledgement)).

**Returns:** P2P returns `GGPO_OK`, or `INVALID_REQUEST` for a value out of
range or below a local player's current delay; spectator and SyncTest
sessions return `UNSUPPORTED`; null returns `INVALID_SESSION`.

Source: [`Peer2PeerBackend::SetMaxFrameDelay()`](../../src/lib/ggpo/backends/p2p.cpp#L725-L740).

### Per-frame execution

#### `ggpo_add_local_input`

```c
GGPOErrorCode ggpo_add_local_input(
    GGPOSession *session,
    GGPOPlayerHandle player,
    void *values,
    int size);
```

Copies one local player's input for the current frame into GGPO. `size` must
equal the session's per-player input size. Call once for every local player on a
normal frame, but never from rollback replay.

**Returns:** `GGPO_OK`; `INVALID_SESSION`; `INVALID_PLAYER_HANDLE`, since
1.1.0 also for a remote player's handle (1.0.0 took the input, returned
`GGPO_OK`, and failed an assertion when that peer's own input arrived);
since 1.1.0 `INVALID_REQUEST` for a null `values` or a `size` other than the
session's input size, checked first (1.0.0 failed an assertion or copied the
wrong length); `NOT_SYNCHRONIZED` before the running event; `IN_ROLLBACK` during replay; or
`PREDICTION_THRESHOLD` when too many unconfirmed frames are already in flight.
SyncTest can return `NOT_SYNCHRONIZED`, and since 1.1.0 `INVALID_REQUEST` when
the input would end past its 18-byte frame buffer. The spectator backend accepts this call
as a no-op; spectator applications should not submit local input.

Source: [`Peer2PeerBackend::AddLocalInput()`](../../src/lib/ggpo/backends/p2p.cpp#L373-L436).

#### `ggpo_synchronize_input`

```c
GGPOErrorCode ggpo_synchronize_input(
    GGPOSession *session,
    void *values,
    int size,
    int *disconnect_flags);
```

Writes the complete input set for the simulation frame into `values`. The
buffer size is the per-player input size multiplied by player count. Call it on
both normal and rollback frames. `disconnect_flags` may be null; otherwise bit
`i` describes the zero-based input slot `i`, not the one-based player number.
A spectator session always reports `0`: the host does not send the players'
disconnect state, so a spectator replays the zeroed inputs of a disconnected
player instead.

**Returns:** P2P returns `GGPO_OK` or `NOT_SYNCHRONIZED`. A spectator can also
return `PREDICTION_THRESHOLD` while waiting for the host or `GENERAL_FAILURE`
if its required buffered frame has already been lost. SyncTest returns
`GGPO_OK`. Since 1.1.0 every backend returns `INVALID_REQUEST`, checked first,
for a null `values`; P2P and spectator sessions also for a `size` below input
size × players, and SyncTest for a negative `size` (1.0.0 failed an assertion
or wrote past the buffer). Null returns `INVALID_SESSION`.

Sources: [`Peer2PeerBackend::SyncInput()`](../../src/lib/ggpo/backends/p2p.cpp#L450-L469)
and [`SpectatorBackend::SyncInput()`](../../src/lib/ggpo/backends/spectator.cpp#L67-L98).

#### `ggpo_advance_frame`

```c
GGPOErrorCode ggpo_advance_frame(GGPOSession *session);
```

Notifies GGPO that the application has advanced deterministic state exactly one
frame. It advances rollback bookkeeping and may save state, poll networking, or
invoke replay callbacks before returning. Call once after every successful
simulation step, including steps performed from `advance_frame`.

**Returns:** `GGPO_OK`, or `INVALID_SESSION` for null. SyncTest mismatches are
reported through the diagnostic handler and `ggpo_get_synctest_result`
rather than an error return.

Source: [`ggpo_advance_frame()`](../../src/lib/ggpo/main.cpp#L154-L161).

#### `ggpo_idle`

```c
GGPOErrorCode ggpo_idle(GGPOSession *session, int timeout_ms);
```

Pumps network protocol events, connection progress, confirmed-frame cleanup,
rollback checks, and time-sync recommendations. Call regularly even when the
game is not advancing. `timeout_ms` is a polling hint; the current P2P backend
does not guarantee that it blocks for exactly that duration.

**Returns:** `GGPO_OK`, or `INVALID_SESSION` for null.

Source: [`ggpo_idle()`](../../src/lib/ggpo/main.cpp#L112-L119) and
[`Peer2PeerBackend::DoPoll()`](../../src/lib/ggpo/backends/p2p.cpp#L210-L278).

### Connection management and diagnostics

#### `ggpo_disconnect_player`

```c
GGPOErrorCode ggpo_disconnect_player(
    GGPOSession *session,
    GGPOPlayerHandle player);
```

Records a local disconnect decision, synchronizes it to the appropriate frame,
and emits `GGPO_EVENTCODE_DISCONNECTED_FROM_PEER`. The event comes once per
player: since 1.1.0 a later peer report of a lower frame for that player
re-simulates from there without a second event. Disconnecting the local
slot causes the P2P backend to disconnect its initialized remote endpoints;
for a remote player's frames between its last input and the current frame,
spectators then get the input the game ran with: that player's last input, or
zeros if it sent none (since 1.1.0; 1.0.0 sent uninitialized bytes, and the
fifth audit pass zeros, so spectators drifted from the host).

**Returns:** P2P returns `GGPO_OK`, `INVALID_PLAYER_HANDLE`, or
`PLAYER_DISCONNECTED`; spectator returns `UNSUPPORTED`; null returns
`INVALID_SESSION`. SyncTest currently inherits a successful no-op and should
not use this operation.

Source: [`Peer2PeerBackend::DisconnectPlayer()`](../../src/lib/ggpo/backends/p2p.cpp#L604-L634).

#### `ggpo_get_network_stats`

```c
GGPOErrorCode ggpo_get_network_stats(
    GGPOSession *session,
    GGPOPlayerHandle player,
    GGPONetworkStats *stats);
```

Zeroes and fills a snapshot for the selected P2P endpoint: queue lengths,
estimated ping, sent bandwidth, and local/remote frame advantage.

**Returns:** P2P returns `GGPO_OK` or `INVALID_PLAYER_HANDLE`; spectator returns
`UNSUPPORTED`; null returns `INVALID_SESSION`. SyncTest currently reports
success without populating statistics, so only use this function with P2P.

Source: [`Peer2PeerBackend::GetNetworkStats()`](../../src/lib/ggpo/backends/p2p.cpp#L683-L698).

#### `ggpo_set_disconnect_timeout`

```c
GGPOErrorCode ggpo_set_disconnect_timeout(
    GGPOSession *session,
    int timeout_ms);
```

Sets the P2P interval without received packets before final disconnection.
Zero disables automatic disconnect and the
`GGPO_EVENTCODE_CONNECTION_INTERRUPTED` events. The timeout applies only once
a peer is running: a peer that never finishes synchronizing produces no event.
Existing initialized players are updated immediately, spectators already added
keep their value, and future players and spectators inherit the stored value.

**Returns:** `GGPO_OK` for P2P, `UNSUPPORTED` for spectator/SyncTest, or
`INVALID_SESSION` for null.

Source: [`Peer2PeerBackend::SetDisconnectTimeout()`](../../src/lib/ggpo/backends/p2p.cpp#L742-L752).

#### `ggpo_set_disconnect_notify_start`

```c
GGPOErrorCode ggpo_set_disconnect_notify_start(
    GGPOSession *session,
    int timeout_ms);
```

Sets the no-packet interval before GGPO emits
`GGPO_EVENTCODE_CONNECTION_INTERRUPTED`. If traffic resumes before final
disconnect, GGPO emits `GGPO_EVENTCODE_CONNECTION_RESUMED`. It needs a non-zero
disconnect timeout, applies only to running peers, and reaches existing
spectators the same way as the disconnect timeout.

**Returns:** `GGPO_OK` for P2P, `UNSUPPORTED` for spectator/SyncTest, or
`INVALID_SESSION` for null.

Source: [`Peer2PeerBackend::SetDisconnectNotifyStart()`](../../src/lib/ggpo/backends/p2p.cpp#L754-L764).

#### `ggpo_log` and `ggpo_logv`

```c
void ggpo_log(GGPOSession *session, const char *format, ...);
void ggpo_logv(GGPOSession *session, const char *format, va_list args);
```

Formats diagnostic text through the selected backend. `ggpo_logv` exists for
callers that already hold a `va_list`; `ggpo_log` constructs one. A null session
is silently ignored. These functions return no status and must not be used as a
gameplay synchronization channel.

Nothing is written unless the environment variable `ggpo.log` is `1` (or
`true`) and `ggpo.log.ignore` is not; GGPO's own log lines follow the same
rule. The output goes to `log-<pid>.log` in the working directory, and
`ggpo.log.timestamps=1` prefixes each line with the time since the first one.
In a SyncTest session with [`ggpo_set_synctest_logging`](#ggpo_set_synctest_logging)
on, lines written while a frame runs go to that frame's
`synclogs/log-<frame>-original.log` or `-replay.log` instead, whatever
`ggpo.log` says (since 1.1.0; before, they never reached those files).

Source: [`ggpo_log()` and `ggpo_logv()`](../../src/lib/ggpo/main.cpp#L23-L38),
[`log.cpp`](../../src/lib/ggpo/log.cpp).

### SyncTest results and diagnostics

These functions are new in 1.1.0.

#### `ggpo_set_diagnostic_handler`

```c
typedef int (GGPO_CALL *GGPODiagnosticHandler)(const GGPODiagnostic *diagnostic,
                                               void *user);
void ggpo_set_diagnostic_handler(GGPODiagnosticHandler handler, void *user);
```

Installs one process-wide handler; `NULL` removes it. It is process-wide
because assertions can fire outside any session, so set it before starting
sessions. The handler runs on the thread that called into GGPO and must not
call back into a session. `message` is valid only during the call.

| Kind | Reported when | After the handler returns |
| --- | --- | --- |
| `GGPO_DIAGNOSTIC_ASSERTION` | An internal invariant failed | On POSIX, a `GGPO assertion failed:` line on stderr in every case; on Windows, a message box unless the handler returned non-zero. Then the process exits with `EXIT_FAILURE` |
| `GGPO_DIAGNOSTIC_SEND_FAILED` | A UDP send failed; the packet was dropped | Nothing more |
| `GGPO_DIAGNOSTIC_RECEIVE_FAILED` | A UDP receive failed; the receive loop goes on | Nothing more |
| `GGPO_DIAGNOSTIC_SYNCTEST_MISMATCH` | A SyncTest replay differed from the original | As for an assertion (stderr line on POSIX, message box on Windows unless suppressed); the session continues |

The two network kinds are rate-limited per kind: the first 10, then every
100th. Without a handler, GGPO behaves as before: network failures go only
to its log, and assertions and SyncTest mismatches show the default UI.

The handler's return value controls only the blocking UI. On POSIX the
default is a stderr line, which blocks nothing, so it is written whatever the
handler returns: it may be the only trace a crash leaves. Since 1.1.0 a failed
assertion exits with `EXIT_FAILURE` (1.0.0 and the original GGPO exited with
0, which launchers and CI read as a clean exit).

On POSIX, setting `ggpo.debugger.wait=1` in the environment (for example
`env ggpo.debugger.wait=1 ./game`) stops the process with `SIGSTOP` after the
stderr line of an assertion or SyncTest mismatch, whatever the handler
returned. The line names the pid; attach with `gdb -p <pid>` or
`lldb -p <pid>`, or send `SIGCONT` to go on. This takes the place of the
Windows message box, which waits for a click and so leaves time to attach.

Source: [`diagnostics.cpp`](../../src/lib/ggpo/diagnostics.cpp).

#### `ggpo_get_synctest_result`

```c
GGPOErrorCode ggpo_get_synctest_result(GGPOSession *session,
                                       GGPOSyncTestResult *result);
```

Fills `result` with the number of frames whose replay differed so far and
the first such frame (`-1` if none). A frame whose number and checksum both
differ is reported twice but counted once (since 1.1.0; 1.0.0 counted it
twice).

**Returns:** `GGPO_OK` for a SyncTest session; `UNSUPPORTED` for P2P and
spectator sessions; `INVALID_REQUEST` for a null `result`; `INVALID_SESSION`
for null.

Source: [`SyncTestBackend::GetSyncTestResult()`](../../src/lib/ggpo/backends/synctest.cpp).

#### `ggpo_set_synctest_logging`

```c
GGPOErrorCode ggpo_set_synctest_logging(GGPOSession *session, int enabled);
```

Turns the per-frame SyncTest logs under `synclogs/` in the working directory
on (non-zero) or off. Off by default.

**Returns:** `GGPO_OK` for a SyncTest session; `UNSUPPORTED` for P2P and
spectator sessions; `INVALID_SESSION` for null.

Source: [`SyncTestBackend::SetSyncTestLogging()`](../../src/lib/ggpo/backends/synctest.cpp).

### Application messages

New in 1.1.0. Small game-defined messages (chat, rematch requests and the
like) travel to the remote players over the session's own socket. They never
enter the inputs, the saved state or the checksum, so they cannot cause a
rollback. Delivery is not guaranteed and nothing is acknowledged: like any
UDP side channel, the game decides what to resend.

They are off by default, per player: nothing is sent to a player, and nothing
is accepted from one, until `ggpo_enable_app_messages` enables it. Enable it
only for peers that support it, for example as agreed through a lobby.
Releases before 1.1.0 drop the message type, and some older GGPO builds end
the process on it. Peer-to-peer sessions only; spectator and SyncTest
sessions return `UNSUPPORTED`.

#### `ggpo_enable_app_messages`

```c
GGPOErrorCode ggpo_enable_app_messages(GGPOSession *session,
                                       GGPOPlayerHandle player,
                                       int enabled);
```

Enables (non-zero) or disables messages to and from one remote player.
Disabling discards that player's waiting messages.

**Returns:** `GGPO_OK`, also for a remote player who has left, before or
after the 5-second shutdown timer; `INVALID_PLAYER_HANDLE` for the local player or an out-of-range handle;
`UNSUPPORTED` for spectator and SyncTest sessions; `INVALID_SESSION` for
null.

#### `ggpo_send_app_message`

```c
GGPOErrorCode ggpo_send_app_message(GGPOSession *session,
                                    GGPOPlayerHandle player,
                                    int channel,
                                    int tag,
                                    const void *data,
                                    int len);
```

Sends one message to `player`, or with `GGPO_INVALID_HANDLE` to every remote
player that is enabled and running. `channel` (0 to 255) and `tag` (0 to
65535) are opaque to GGPO; `len` is at most `GGPO_MAX_APP_MESSAGE_BYTES`.

**Returns:** `GGPO_OK` (always, for the broadcast); `INVALID_REQUEST` for bad
arguments or a player that is not enabled; `INVALID_PLAYER_HANDLE` for the
local player or an out-of-range handle; `NOT_SYNCHRONIZED` for a player that
is still synchronizing or disconnected, also after the shutdown timer;
`UNSUPPORTED` for
spectator and SyncTest sessions; `INVALID_SESSION` for null.

#### `ggpo_poll_app_message`

```c
int ggpo_poll_app_message(GGPOSession *session,
                          GGPOPlayerHandle *player,
                          int *channel,
                          int *tag,
                          void *data,
                          int *len);
```

Takes one waiting message, going round the players in turn. Returns 1 and
fills the outputs, or 0 when none is waiting (or for a null session or a
backend without messages). `data` must hold `GGPO_MAX_APP_MESSAGE_BYTES`
bytes; the other outputs may be `NULL`. Each player keeps the newest 16
messages and drops older ones. Call it after `ggpo_idle`, which receives
them. Messages that arrived before a player left are still delivered, also
after the shutdown timer.

Source: [`Peer2PeerBackend`](../../src/lib/ggpo/backends/p2p.cpp) and
[`UdpProtocol::SendAppMessage()`](../../src/lib/ggpo/network/udp_proto.cpp).

## Events

| Event code | Meaning | Relevant union member |
| --- | --- | --- |
| `CONNECTED_TO_PEER` | Handshake established | `connected.player` |
| `SYNCHRONIZING_WITH_PEER` | Handshake progress | `synchronizing.player/count/total` |
| `SYNCHRONIZED_WITH_PEER` | One peer finished synchronization | `synchronized.player` |
| `RUNNING` | All required peers are ready | none |
| `DISCONNECTED_FROM_PEER` | Peer is no longer participating; once per player since 1.1.0 | `disconnected.player` |
| `TIMESYNC` | Local client is sufficiently ahead to consider pausing; unequal frame delays bias it ([Networking](Networking.md#quality-and-time-synchronization)) | `timesync.frames_ahead` |
| `CONNECTION_INTERRUPTED` | No packet within notification threshold | player and remaining timeout |
| `CONNECTION_RESUMED` | Packets resumed before final disconnect | `connection_resumed.player` |

Vector War's [`vw_on_event_callback()`](../../src/apps/vectorwar/vectorwar.cpp#L79-L118)
maps these events to presentation-side connection state. For example:

```cpp
case GGPO_EVENTCODE_RUNNING:
   ngs.SetConnectState(Running);
   renderer->SetStatusText("");
   break;
case GGPO_EVENTCODE_CONNECTION_INTERRUPTED:
   ngs.SetDisconnectTimeout(info->u.connection_interrupted.player,
                            timeGetTime(),
                            info->u.connection_interrupted.disconnect_timeout);
   break;
case GGPO_EVENTCODE_CONNECTION_RESUMED:
   ngs.SetConnectState(info->u.connection_resumed.player, Running);
   break;
```

## Errors

Most calls return `GGPOErrorCode`. Check results with `GGPO_SUCCEEDED(result)`.
`GGPO_OK` and `GGPO_ERRORCODE_SUCCESS` are aliases with value zero.

| Code | Value | Meaning and typical response |
| --- | ---: | --- |
| `GGPO_ERRORCODE_GENERAL_FAILURE` | `-1` | Unclassified failure; stop the affected operation and preserve diagnostics |
| `GGPO_ERRORCODE_SUCCESS` | `0` | Operation completed |
| `GGPO_ERRORCODE_INVALID_SESSION` | `1` | Session pointer was null; fix lifetime or initialization logic |
| `GGPO_ERRORCODE_INVALID_PLAYER_HANDLE` | `2` | Handle is not a participating slot in this session |
| `GGPO_ERRORCODE_PLAYER_OUT_OF_RANGE` | `3` | Registration used a player number outside the configured count |
| `GGPO_ERRORCODE_PREDICTION_THRESHOLD` | `4` | Too many unconfirmed frames are in flight, or spectator input is not ready; do not advance this frame |
| `GGPO_ERRORCODE_UNSUPPORTED` | `5` | Selected backend does not implement this operation |
| `GGPO_ERRORCODE_NOT_SYNCHRONIZED` | `6` | Initial synchronization has not completed; keep polling and wait for `RUNNING` |
| `GGPO_ERRORCODE_IN_ROLLBACK` | `7` | Fresh local input was submitted during replay; use synchronized historical input instead |
| `GGPO_ERRORCODE_INPUT_DROPPED` | `8` | Reserved public result; no current backend return site |
| `GGPO_ERRORCODE_PLAYER_DISCONNECTED` | `9` | Target player was already disconnected |
| `GGPO_ERRORCODE_TOO_MANY_SPECTATORS` | `10` | P2P host already has `GGPO_MAX_SPECTATORS` |
| `GGPO_ERRORCODE_INVALID_REQUEST` | `11` | Request is invalid in the current phase, such as adding a spectator after startup |

Do not treat every non-success result as fatal. `NOT_SYNCHRONIZED` and
`PREDICTION_THRESHOLD` normally mean the application should skip simulation for
that iteration, continue polling, and retry on a later frame.

## Minimal frame-loop example

```cpp
Input local = read_local_input();
GGPOErrorCode result = ggpo_add_local_input(session, local_handle,
                                            &local, sizeof(local));

Input all_players[2] = {};
int disconnect_flags = 0;
if (GGPO_SUCCEEDED(result)) {
    result = ggpo_synchronize_input(session, all_players,
                                    sizeof(all_players), &disconnect_flags);
}

if (GGPO_SUCCEEDED(result)) {
    advance_deterministic_state(all_players, disconnect_flags);
    ggpo_advance_frame(session);
    render_current_state();
}

ggpo_idle(session, 0);
```

Rollback uses the same simulation step through the application's `advance_frame`
callback, but it should not sample new device input or render replay frames.
