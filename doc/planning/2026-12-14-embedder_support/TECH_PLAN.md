# TECH_PLAN — Embedder support

Status: Approved 2026-12-14 (D1 revised 2026-12-20). M0–M5 merged (#44–#51); M6, the 1.1.0 release, open

[Product brief](PRD.md) · [Progress](PROGRESS.md)

## Contents

- [Verified baseline](#verified-baseline)
- [Design](#design)
  - [W1: delay increase](#w1-delay-increase)
  - [W2: disconnect before any input](#w2-disconnect-before-any-input)
  - [W3: diagnostic handler](#w3-diagnostic-handler)
  - [W4: SyncTest results](#w4-synctest-results)
  - [W5: graceful close](#w5-graceful-close)
  - [W6: application messages](#w6-application-messages)
  - [W7: release packaging](#w7-release-packaging)
  - [W8: Windows receive loop](#w8-windows-receive-loop)
- [Public surface](#public-surface)
- [Tests](#tests)
- [Decisions](#decisions)
- [Rollout](#rollout)
- [Risks](#risks)

## Verified baseline

Facts from `e5a8b79` (`master`) and the `v1.0.0` release packages:

- `Peer2PeerBackend::AddLocalInput` (`p2p.cpp:266`) sends only the new input.
  When the delay rose, `InputQueue::AdvanceQueueHead` (`input_queue.cpp:270`)
  already padded the queue by repeating the last input, so the sent frame
  jumps from `N` to `N + 1 + increase`. The receiving `UdpProtocol` requires
  consecutive frames. Measured by M0-T02 (10 runs, Linux): in 8 the sender
  stops in the `udp_proto.cpp:130` `ASSERT` (`last.frame + 1 ==
  start_frame`) and exits with status 0; in 2 the peers finish with
  different checksums, a silent desync.
- `ASSERT` (`types.h:51`) logs, calls `ggpo_platform::AssertFailed` and then
  `exit(0)`. On Windows, `AssertFailed` shows `MessageBoxA`
  (`platform_windows.cpp:50`); on POSIX it writes to `stderr`
  (`platform_posix.cpp:64`). There is no hook; the library has 53 `ASSERT`s.
- `Udp::SendTo` (`udp.cpp:44`) already treats a failed send as a dropped
  packet (`76794e3`) and only calls `Log`.
- `Udp::OnLoopPoll` stops reading on `IO_ERROR`; on Windows, a peer's ICMP
  "port unreachable" comes back as `WSAECONNRESET` on `recvfrom` because
  `SIO_UDP_CONNRESET` is left on.
- `SyncTestBackend::RaiseSyncError` (`synctest.cpp:161`) ends in
  `AssertFailed` and then returns: the session continues. On POSIX it only
  writes to `stderr`; on Windows each mismatch blocks on a `MessageBoxA`.
  `BeginLog` (`synctest.cpp:184`) writes under `synclogs/`, always: two files
  per frame with a check distance of 1 (M0-T03: 120 files for 60 frames).
- `ggpo_close_session` (`main.cpp:156`) only deletes the session. The
  `disconnect_requested` bit of `Input` (`udp_proto.cpp:154`) is honored on
  receipt (`udp_proto.cpp:535`) but only set after `Disconnect()`, and no
  input is sent afterwards.
- `UdpMsg` (`udp_msg.h`) defines types 0–7, packed with `#pragma pack(1)`.
  `IsValidPacketSize` rejects any other type and any size mismatch, so an
  unknown type is dropped. The dispatch table is `udp_proto.cpp:313`.
- The Linux SDK is built in `docker/linux/Dockerfile` (`FROM ubuntu:24.04`).
  The [Linux support plan](../2026-11-07-linux_support/PRD.md) set a glibc
  ceiling of 2.39, enforced by `scripts/ci/audit_linux_sdk.py --max-glibc 2.39`.
  `v1.0.0` is within it: `libGGPO.a` references `__isoc23_strtol` and
  `libGGPO.so` requires `GLIBC_2.38`.
- The Android SDK targets API 21. The [Android support plan](../2026-11-11-android_support/TECH_PLAN.md)
  says the newest NDK LTS is pinned, but every workflow, the release included
  (`release-packages.yml:266`), uses `$ANDROID_NDK_LATEST_HOME`; `v1.0.0` came
  out of NDK r30.
- The MinGW SDKs are built with MSYS2 gcc 16.2 (MSVCRT) and record it in
  `share/GGPO/TOOLCHAIN.txt`.
- Frame Perfect's patch 7 sends type 8 as
  `{ uint8 kind; uint16 id; uint16 len; uint8 data[640]; }` after the header,
  through the normal sequenced send, only to endpoints in `Running`, and keeps
  a queue of 15 messages per endpoint, dropping the oldest. Its packet size is
  `header + 5 + len`, which passes an exact-size check.

## Design

### W1: delay increase

Before sending the new local input, `AddLocalInput` sends the inputs for the
frames between the last frame sent and the new one, read back from the queue
that `AdvanceQueueHead` already filled
([`p2p.cpp`](../../../src/lib/ggpo/backends/p2p.cpp), `Peer2PeerBackend::AddLocalInput`).

```mermaid
sequenceDiagram
    participant A as Sender (delay 0 to 3 at frame N)
    participant B as Receiver
    Note over A: v1.0.0
    A->>B: Input frame N
    A->>B: Input frame N+4
    Note over B: ASSERT last.frame + 1 == start_frame,<br/>or a silent desync
    Note over A: 1.1.0
    A->>B: Input frame N
    A->>B: Inputs N+1 to N+3 (padding the queue repeated)
    A->>B: Input frame N+4
    Note over B: every frame in order
```

```cpp
// v1.0.0: only the new input is sent
Log("setting local connect status for local queue %d to %d", queue, input.frame);
_local_connect_status[queue].last_frame = input.frame;
// Send the input to all the remote players.
...

// 1.1.0: the padded frames first, then the new input
int previous_frame = _local_connect_status[queue].last_frame;
_local_connect_status[queue].last_frame = input.frame;
for (int frame = previous_frame + 1;
     previous_frame != GameInput::NullFrame && frame < input.frame;
     frame++) {
   GameInput padding;
   if (!_sync.GetConfirmedLocalInput(queue, frame, &padding)) {
      break;
   }
   SendToEndpoints(padding);
}
SendToEndpoints(input);
```

`Sync::GetConfirmedLocalInput` wraps `InputQueue::GetConfirmedInput`. This is
the same sequence Frame Perfect's patch 9 sends, so mixed sessions agree.

### W2: disconnect before any input

Planned and owned by [no_input_disconnect](../2026-11-26-no_input_disconnect/TECH_PLAN.md)
(#43). This plan only requires it in the same release.

### W3: diagnostic handler

One process-wide handler, because assertions fire without a session:

```c
typedef enum {
   GGPO_DIAGNOSTIC_ASSERTION,       /* fatal: the process exits after the handler */
   GGPO_DIAGNOSTIC_SEND_FAILED,     /* a UDP send was dropped */
   GGPO_DIAGNOSTIC_RECEIVE_FAILED,  /* recvfrom failed; the loop goes on (W8) */
   GGPO_DIAGNOSTIC_SYNCTEST_MISMATCH
} GGPODiagnosticKind;

typedef struct {
   GGPODiagnosticKind kind;
   const char        *message;  /* valid only during the call */
} GGPODiagnostic;

/* Returns non-zero to skip the default UI for an assertion (D1). */
typedef int (GGPO_CALL *GGPODiagnosticHandler)(const GGPODiagnostic *d, void *user);

GGPO_API void GGPO_CALL ggpo_set_diagnostic_handler(GGPODiagnosticHandler h, void *user);
```

```mermaid
flowchart TD
    A["ASSERT fails, or a SyncTest mismatch"] --> H{"handler installed?"}
    H -->|no| UI["show_ui = true"]
    H -->|yes| R{"handler returns"}
    R -->|0| UI
    R -->|non-zero| NoUI["show_ui = false"]
    UI --> P["ggpo_platform::AssertFailed(message, show_ui)"]
    NoUI --> P
    P --> Win["Windows: MessageBoxA only if show_ui"]
    P --> Posix["POSIX: stderr line always,<br/>ggpo.debugger.wait set: SIGSTOP"]
    Win --> X{"ASSERT?"}
    Posix --> X
    X -->|yes| E["exit(EXIT_FAILURE)<br/>(v1.0.0: exit(0))"]
    X -->|SyncTest mismatch| C["session continues (D2)"]
```

```cpp
// v1.0.0 (types.h)
         ggpo_platform::AssertFailed(assert_buf);           \
         exit(0);                                           \

// 1.1.0
         ggpo_diagnostics::AssertionFailed(assert_buf);     \
         exit(EXIT_FAILURE);                                \

// diagnostics.cpp: the handler decides only the blocking UI
ggpo_platform::AssertFailed(message, Report(GGPO_DIAGNOSTIC_ASSERTION, message));
```

- `ASSERT` builds its text as today, calls the handler, then
  `ggpo_platform::AssertFailed(message, show_ui)` with `show_ui` false when
  the handler returned non-zero, then exits with `EXIT_FAILURE` (D1, revised
  2026-12-20).
- `AssertFailed` on POSIX writes its `stderr` line whatever `show_ui` is: it
  blocks nothing and may be the only trace. With `ggpo.debugger.wait` set it
  then prints the pid and stops the process with `SIGSTOP` until a debugger
  attaches or `SIGCONT` arrives. On Windows it shows `MessageBoxA` only when
  `show_ui` is true.
- Network kinds (`SEND_FAILED`, `RECEIVE_FAILED`) are rate-limited per kind:
  the first 10, then every 100th, so a dead network cannot flood the game's
  log. Assertions and SyncTest mismatches always go through, so a handler can
  count them exactly.
- The handler must not call back into the session.

### W4: SyncTest results

- `RaiseSyncError` counts the mismatch, records the first mismatching frame
  and reports a `GGPO_DIAGNOSTIC_SYNCTEST_MISMATCH`, then calls
  `AssertFailed` as `ASSERT` does (the handler decides only `show_ui`). The session then continues, as on `master` (D2).
- `ggpo_get_synctest_result(session, GGPOSyncTestResult *out)` fills
  `{ int mismatches; int first_mismatch_frame; }`; on a non-SyncTest session
  it returns `GGPO_ERRORCODE_UNSUPPORTED`.
- Per-frame logs (`BeginLog`) are written only when enabled (D3).

```cpp
// v1.0.0 (synctest.cpp)
SyncTestBackend::BeginLog(int saving)
{
   EndLog();

   char filename[1024];
   ggpo_platform::EnsureDirectory("synclogs");

// 1.1.0
SyncTestBackend::BeginLog(int saving)
{
   EndLog();
   // Two files per frame add up quickly, so they are opt-in (D3).
   if (!_logging) {
      return;
   }
```

```c
/* 1.1.0: a game that diffs those files turns them back on */
ggpo_set_synctest_logging(session, 1);
```

### W5: graceful close

`UdpProtocol::SayGoodbye()` moves a `Running` endpoint to `Disconnected` and
sends three `Input` messages with `disconnect_requested` set, each with its own
sequence number (so one loss does not lose the notice). The P2P backend calls
it on every remote endpoint when the session closes (D4); other backends do
nothing. The receiver already raises `DISCONNECTED_FROM_PEER` on that bit, so
any peer, including GGPO without this change, reacts at once. This matches
Frame Perfect's patch 5 byte for byte.

```mermaid
sequenceDiagram
    participant A as Peer A (closes)
    participant B as Peer B
    Note over A,B: v1.0.0
    A->>A: ggpo_close_session: delete
    Note over B: no packets, DISCONNECTED_FROM_PEER<br/>after the timeout (about 4900 ms in M0-T04)
    Note over A,B: 1.1.0
    A->>A: ggpo_close_session: OnClose()
    A->>B: Input, disconnect_requested (seq n)
    A->>B: Input, disconnect_requested (seq n+1)
    A->>B: Input, disconnect_requested (seq n+2)
    Note over B: DISCONNECTED_FROM_PEER at once<br/>(1–2 ms in M3-T01)
```

```cpp
// v1.0.0 (main.cpp)
   delete ggpo;
   return GGPO_OK;

// 1.1.0
   ggpo->OnClose();   // P2P: SayGoodbye() on every running player endpoint
   delete ggpo;
   return GGPO_OK;

// udp_proto.cpp
UdpProtocol::SayGoodbye()
{
   if (!_udp || _current_state != Running) {
      return;
   }
   _current_state = Disconnected;   // sets disconnect_requested on what follows
   for (int i = 0; i < 3; i++) {
      SendPendingOutput();
   }
}
```

### W6: application messages

Wire: message type 8.

```c
struct {                 /* after the header, packed */
   uint8   channel;
   uint16  tag;
   uint16  len;          /* 0..640 */
   uint8   data[640];
} app_message;
```

- `IsValidPacketSize` accepts type 8 when `len <= 640` and the packet is
  exactly `header + 5 + len` bytes; the dispatch table gets `OnAppMessage`
  ([`udp_msg.h`](../../../src/lib/ggpo/network/udp_msg.h)).

```cpp
// v1.0.0 (udp_msg.h): type 8 is not a message; the packet is dropped
   enum MsgType { ..., KeepAlive = 6, InputAck = 7 };
      if (len < header_size || hdr.type < SyncRequest || hdr.type > InputAck) {
         return false;
      }

// 1.1.0
   enum MsgType { ..., InputAck = 7,
      AppMessage    = 8    /* off unless the game enables it per player */
   };
   enum { MAX_APP_MESSAGE_BYTES = 640 };
      if (len < header_size || hdr.type < SyncRequest || hdr.type > AppMessage) {
         return false;
      }
      if (hdr.type == AppMessage) {
         const int prefix = (int)((char *)&u.app_message.data - (char *)&u.app_message);
         if (len < header_size + prefix ||
             u.app_message.len > MAX_APP_MESSAGE_BYTES) {
            return false;
         }
      }
```

```mermaid
sequenceDiagram
    participant GA as Game A
    participant A as Session A
    participant B as Session B
    participant GB as Game B
    GA->>A: ggpo_enable_app_messages(B, 1)
    GB->>B: ggpo_enable_app_messages(A, 1)
    GA->>A: ggpo_send_app_message(B, channel, tag, data, len)
    A->>B: type 8 (sequenced, not acknowledged)
    Note over B: kept only if A is enabled,<br/>newest 16 per player
    GB->>B: ggpo_poll_app_message(...)
    B-->>GB: 1, sender A, channel, tag, data
    Note over A,B: never in inputs, saved state or checksums
```

A disabled player gets nothing: `ggpo_send_app_message` returns
`GGPO_ERRORCODE_INVALID_REQUEST`, and type 8 from that player is dropped.
- Sent through the normal sequenced send, only to endpoints in `Running`.
  No acknowledgement or retransmission in the library: the game owns delivery,
  as it would on any UDP side channel.
- **Off by default, per player.** The library never puts type 8 on the wire
  for a player the game has not enabled, and drops incoming type 8 from such a
  player. Unpatched GGPO ends the process on an unknown type, so this is the
  safety rule for mixed peers.
- Each endpoint keeps a bounded receive queue (16 by default), dropping the
  oldest when full.
- `channel` and `tag` are opaque to the library. Frame Perfect maps its
  `kind` and `id` onto them, which keeps its existing clients compatible.
- Spectator and SyncTest backends return `GGPO_ERRORCODE_UNSUPPORTED`.

```c
GGPO_API GGPOErrorCode GGPO_CALL ggpo_enable_app_messages(GGPOSession *, GGPOPlayerHandle player, int enabled);
GGPO_API GGPOErrorCode GGPO_CALL ggpo_send_app_message(GGPOSession *, GGPOPlayerHandle player,
                                                       int channel, int tag, const void *data, int len);
/* Returns 1 and fills the outputs when a message was waiting, 0 when none. */
GGPO_API int GGPO_CALL ggpo_poll_app_message(GGPOSession *, GGPOPlayerHandle *player,
                                             int *channel, int *tag, void *data, int *len);
```

`player` may be `GGPO_INVALID_HANDLE` in `ggpo_send_app_message` to mean every
enabled remote player. Messages never enter the input queue, the saved state
or the checksum, so they cannot cause a rollback.

### W7: release packaging

- Linux: build the release SDK in an image whose glibc is the floor (D6),
  and add a symbol audit to the release job that fails on any `GLIBC_` version
  above it, in both `libGGPO.a` (via a test link) and `libGGPO.so`. The
  compatibility lane keeps testing on the current Ubuntu too.
- Android: replace `$ANDROID_NDK_LATEST_HOME` with a pinned NDK (D7), record
  it in the package as the MinGW SDKs do (`TOOLCHAIN.txt`), and add a
  consumer build with the minimum supported NDK to the release checks.

```mermaid
flowchart LR
    Tag["tag push (M6)<br/>or manual dry run"] --> L["Linux job:<br/>docker/linux-release (Ubuntu 22.04)"]
    L --> LA["audit_linux_sdk.py --max-glibc 2.35<br/>libGGPO.so + consumer programs (covers libGGPO.a)"]
    Tag --> A["Android job:<br/>install NDK 27.3.13750724, check revision"]
    A --> AT["TOOLCHAIN.txt in the archive"]
    A --> AC["consumers for every ABI and linkage,<br/>from the extracted archive"]
    LA --> P["publish (tag only)"]
    AC --> P
```

```yaml
# v1.0.0 (release-packages.yml)
          file: docker/linux/Dockerfile          # FROM ubuntu:24.04, glibc 2.39
          python3 scripts/linux/build_in_container.py \
              -DCMAKE_TOOLCHAIN_FILE="$ANDROID_NDK_LATEST_HOME/build/cmake/android.toolchain.cmake" \

# 1.1.0
          file: docker/linux-release/Dockerfile  # FROM ubuntu:22.04, glibc 2.35
          python3 scripts/linux/build_in_container.py \
            --image ggpo-linux-release:sdk \
            --max-glibc 2.35 \
      NDK_VERSION: "27.3.13750724"                # pinned LTS; also the minimum (D7)
              -DCMAKE_TOOLCHAIN_FILE="$NDK/build/cmake/android.toolchain.cmake" \
```

The compatibility lanes keep the Ubuntu 24.04 image and the 2.39 default
(`build_in_container.py --max-glibc` defaults to it).

### W8: Windows receive loop

Turn `SIO_UDP_CONNRESET` off when the socket is created, and treat any
remaining `WSAECONNRESET` on receive as "nothing to read from that peer" and
keep reading, with a `GGPO_DIAGNOSTIC_RECEIVE_FAILED` (from M2). A poll stops
after 16 failed receives, so a socket that keeps failing cannot spin the
loop; the rest is read on the next poll.

```cpp
// v1.0.0 (udp.cpp, Udp::OnLoopPoll)
      if (result == ggpo_platform::IO_ERROR) {
         Log("receive failed.\n");
         break;                       // datagrams behind the error wait a poll
      }

// 1.1.0
      if (result == ggpo_platform::IO_ERROR) {
         ...
         ggpo_diagnostics::Report(GGPO_DIAGNOSTIC_RECEIVE_FAILED, message);
         if (++errors >= MAX_RECEIVE_ERRORS_PER_POLL) {   // 16
            break;
         }
         continue;
      }

// platform_windows.cpp, UdpSocket::OpenAndBind (new)
   BOOL report_connreset = FALSE;
   DWORD returned = 0;
   WSAIoctl(_impl->socket, SIO_UDP_CONNRESET, &report_connreset, ...);
```

## Public surface

Additive only, recorded in `tests/baseline/*/exports*.txt` and the ABI checks:

| Addition | Workstream |
| --- | --- |
| `GGPODiagnosticKind`, `GGPODiagnostic`, `GGPODiagnosticHandler`, `ggpo_set_diagnostic_handler` | W3 |
| `GGPOSyncTestResult`, `ggpo_get_synctest_result`, `ggpo_set_synctest_logging` (D3) | W4 |
| `ggpo_enable_app_messages`, `ggpo_send_app_message`, `ggpo_poll_app_message` | W6 |
| A graceful-close call, only if D4 chooses one | W5 |

The existing `GGPO_ERRORCODE_UNSUPPORTED` covers the unsupported cases. No
existing struct, enum value or signature changes. The project
version becomes `1.1.0`.

## Tests

Every new behavior gets a test that fails on `v1.0.0` first; existing tests
are kept unchanged.

| Workstream | Test |
| --- | --- |
| W1 | Two-peer contract: one peer raises its delay from 0 to 3 at frame 200; both reach the same checksum. Plus an input-queue unit contract for the padded frames. |
| W3 | Negative contract: a forced `ASSERT` with a handler installed records the text and kind before exit; with the handler returning non-zero, no default UI (Windows: no `MessageBoxA`, checked through the platform seam). Send failures reach the handler and are rate-limited. |
| W3 (D1 revised) | Native adapter: exit status 1 with and without a handler; POSIX `stderr` line even when suppressed, none on Windows; `ggpo.debugger.wait` stops the process (`SIGSTOP`) and it exits after `SIGCONT`; SyncTest mismatches keep their `stderr` line under a suppressing handler. Fake adapter: the platform is reached once whether or not the UI is shown |
| W4 | SyncTest with a forced checksum mismatch: the count and first frame are reported; the session continues (D2); no `synclogs/` files unless enabled. |
| W5 | Two-peer contract: closing one session makes the other report `DISCONNECTED_FROM_PEER` well before the disconnect timeout; three `Input` messages with the bit on the wire. |
| W6 | Wire vectors for type 8 (exact bytes); loopback send/poll, both directions, with `player` reported; nothing on the wire while disabled (packet capture); disabled peer's type 8 dropped; malformed type 8 (`len > 640`, size mismatch) dropped; messages leave inputs, rollbacks and checksums unchanged. |
| W7 | Release-job audits: glibc ceiling on Linux; recorded NDK and a minimum-NDK consumer build on Android. |
| W8 | Native contract on every platform: after a send to a closed port, the next receive returns a live peer's datagram, not an error. Portable contract: a failed receive does not stop the loop, and a socket that keeps failing stops after 16 per poll. |
| All | The cross-platform E2E matrix runs unchanged; the exports and ABI checks list the additions. |

Mixed-version behavior against Frame Perfect's vendored GGPO is proven on the
Frame Perfect side (its mixed-build session tests), since its patched sources
cannot be brought into this repository; the W1, W5 and W6 wire vectors here pin
the bytes that make it work.

## Decisions

Every recommendation was accepted by the owner: D1–D7 on 2026-12-14, D2 revised the same day, D1 revised on 2026-12-20, D8, D9 and D10 on 2026-12-23.

| # | Question | Recommendation | Owner's decision |
| --- | --- | --- | --- |
| D1 | May the handler skip the default assertion UI? Does the process still exit? | Yes to skipping the UI (a game shows its own message or none on a server). The exit stays as today; changing it is a separate, wider change. | Accepted; superseded by the 2026-12-20 revision |
| D1 (revised 2026-12-20) | Same questions, after review of #48 on non-Windows platforms | The handler suppresses only blocking UI: the POSIX `stderr` line is always written. A failed assertion exits with `EXIT_FAILURE`, not 0 (owner's choice: an assertion must not look like a clean exit); `exit` rather than `abort` keeps atexit hooks and avoids a second Windows debug-runtime dialog. No dialogs on POSIX (no portable API; headless hosts would block); instead `ggpo.debugger.wait` stops the process for a debugger. Behavior changes for the release notes; no ABI or API change | Accepted |
| D2 | SyncTest default on mismatch | Revised on 2026-12-14. The first decision (keep ending the process, add an opt-in to continue) assumed `master` exits; M0-T03 showed it reports and continues. Decision: keep that default, reported through the diagnostic handler; no option. Existing users see no change. | Accepted |
| D3 | Per-frame SyncTest logs | Opt-in through `ggpo_set_synctest_logging(session, 1)`. A behavior change for current users, justified by the disk cost; noted in the release notes. | Accepted |
| D3 (revised 2026-12-26) | Same question, after Frame Perfect's SyncTest report was found to need the callback | Only GGPO's own per-frame files are opt-in. `log_game_state` is called on every checksum mismatch again, original then replay, as in 1.0.0 and Frame Perfect's patch 4: the callback is the game's, and Frame Perfect diffs the two states in memory (`host_log_state`). 1.1.0 skipped the calls with the logs off; fixed in 1.1.1 | Accepted (owner, 2026-12-26) |
| D4 | Graceful close inside `ggpo_close_session` or a separate call | Inside `ggpo_close_session` for P2P sessions: every game benefits and needs no new call; the bit is already understood by all peers. | Accepted |
| D5 | Poll or event callback for application messages | Poll: the event union is too small for a 640-byte payload, and polling fits the frame loop. | Accepted |
| D6 | glibc ceiling of the Linux package | Lower the Linux support plan's 2.39 to 2.35 (Ubuntu 22.04 LTS base image). A widening: everything that runs `v1.0.0` still runs, and Ubuntu 22.04, Mint 21 and Debian 12 are added. Cost: the older image's compiler, and the audit set to 2.35. | Accepted |
| D7 | Pinned and minimum Android NDK | Not a floor change (API 21 stays): carry out the Android support plan's pin of the newest NDK LTS (r27), which the workflows never applied; the minimum consumer NDK is the same LTS. | Accepted |
| D8 | Release notes for 1.1.0 | A short "What changes in 1.1.0" section at the top of `.github/release-notes.md` with the main behavior changes, linking the Developer Guide's "Upgrading from 1.0.0" table, rather than the whole list or a link alone; the next release replaces the section (owner, 2026-12-23). The file keeps no table of contents (the audit plan's D6) | Accepted |
| D9 | macOS CI while GitHub gives this account no macOS runners (since 2026-12-21; none at all after 05:59 UTC on 2026-12-23, $0 billed, Actions operational) | Continue with the macOS jobs excused: the aggregates already waive jobs cancelled with no runner. Tests of the changes since #89 on macOS wait for runners to come back; packaging the release still needs one, since the publish job depends on both macOS packages (owner, 2026-12-23) | Accepted |
| D10 | Publishing a tag when the macOS package jobs cannot finish | The publish job runs after unfinished jobs and asks `runner_availability.py --scope release`: a macOS package that never got a runner, or that the owner cancelled by hand, is excused and the other platforms publish, with the release text naming what is missing. Any other failure, or a cancel of any other package, publishes nothing. This replaces D9's "packaging the release still needs one" (owner, 2026-12-23) | Accepted |

## Rollout

| Milestone | Depends | Deliverable |
| --- | --- | --- |
| M0 | — | Decisions D1–D7 recorded; failing tests for W1, W3, W4 and W5 on `master` |
| M1 | M0 | W1 and W8 |
| M2 | M0 | W3 and W4 |
| M3 | M0 | W5 |
| M4 | M0 | W6 |
| M5 | M0 | W7 |
| M6 | M1–M5, W2 (#43) | `v1.1.0` release: notes, packages, exports baselines; Frame Perfect informed |

M1 to M5 are independent and can land in any order. They land as a
`gh stack`, one pull request per milestone:

```mermaid
flowchart LR
    P["#44 plan"] --> M0["#45 M0<br/>failing contracts"]
    M0 --> M1["#47 M1<br/>W1, W8"]
    M1 --> M2["#48 M2<br/>W3, W4"]
    M2 --> M3["#49 M3<br/>W5"]
    M3 --> M4["#50 M4<br/>W6"]
    M4 --> M5["#51 M5<br/>W7"]
    M5 --> D["#52 docs<br/>parity notice"]
    D --> M6["M6<br/>v1.1.0"]
    W2["#43 W2"] --> M6
    classDef merged fill:#d4edda,stroke:#28a745
    class P,M0,M1,M2 merged
```

Green: merged.

## Risks

- **Type 8 is reserved for good.** A later generic change must stay
  compatible with this layout or take a new type.
- **A game forgets to enable application messages.** Nothing is sent, and
  sends return an error naming the reason, so the failure is visible.
- **Graceful close changes timing for existing games.** Peers now see a
  disconnect sooner; nothing they receive is new to them.
- **Older build image for Linux.** The SDK build needs a CMake and compiler
  that 22.04 provides; the compatibility lanes keep testing on newer systems.
