# PRD — Embedder support

Status: Approved 2026-12-14 (D1 revised 2026-12-20)

Source: `e5a8b79` (`master`), release `v1.0.0`

Scope: the library changes that let a shipping game use the released
ggpo-next packages instead of a patched copy of GGPO, keeping its behavior and
its wire compatibility with clients already in players' hands. The driver is
Frame Perfect (an FBNeo-based fighting game client, Windows x86/x64, Linux and
Android), but every change here must make sense for any game that embeds
ggpo-next; anything only Frame Perfect needs stays in Frame Perfect.
Excluded: changes to rollback or prediction semantics, to wire message types
0–7, and to existing public signatures.

[Technical plan](TECH_PLAN.md) · [Progress](PROGRESS.md)

## Contents

- [Motivation](#motivation)
- [Outcomes](#outcomes)
- [Workstreams](#workstreams)
- [Success and constraints](#success-and-constraints)
- [Compatibility with existing clients](#compatibility-with-existing-clients)
- [Decisions](#decisions)
- [Out of scope](#out-of-scope)
- [Downstream](#downstream)

## Motivation

Frame Perfect ships GGPO as vendored sources with nine local patches. Its
ROM-free netcode suite (two-process sessions, a NAT lab and cross-machine
pairs over Tailscale) now pins what that copy does, and a comparison with
ggpo-next `v1.0.0` shows:

- Patches for MinGW, GCC and Linux, the non-fatal UDP send and packet
  validation are already in ggpo-next.
- The rest are gaps any embedder would hit: raising the input delay
  mid-match stops the sender in an `ASSERT` or silently desynchronizes the
  peers, a library `ASSERT` shows a message box and exits with nothing for the
  game to log, a SyncTest mismatch blocks on a message box on Windows and
  leaves no count to query,
  closing a session leaves the peer waiting for the disconnect timeout, and
  there is no way to send small application messages (chat, rematch requests)
  over the session's socket.
- The released packages cannot be linked everywhere a game ships: the Linux
  package needs glibc 2.38 (Ubuntu 24.04 and newer), and the Android package
  is built with whatever NDK the runner has.

Closing these gaps lets Frame Perfect, and any similar game, take the released
package for each platform and delete its patched copy.

```mermaid
flowchart LR
    subgraph today["Today"]
        G1["Game"] --> V["Vendored GGPO<br/>+ 9 local patches"]
    end
    subgraph after["After v1.1.0"]
        G2["Game"] --> R["Released ggpo-next package<br/>(Linux, Windows, Android)"]
        G2 -. "diagnostic handler,<br/>SyncTest result,<br/>app messages" .-> R
    end
    today ==>|"W1–W8"| after
```

## Outcomes

- Every Frame Perfect platform links the released ggpo-next package of a
  new minor version (`v1.1.0`), with no patched GGPO sources in the game.
- A game can change its input delay mid-match without crashing either peer.
- A game receives the text of a library assertion and of non-fatal network
  diagnostics, and may replace the default assertion UI.
- A SyncTest run can report mismatches as a result instead of ending the
  process, and per-frame log files are opt-in.
- Closing a P2P session tells the remote peers at once.
- A game can exchange small messages with each remote player, peer to peer,
  outside the synchronized inputs, and only with peers it knows accept them.
- The Linux package runs on glibc 2.35 and newer; the Android package is
  built with a pinned NDK and links with the current LTS NDK.
- Sessions between a new client and an existing Frame Perfect client keep
  working, chat included ([Compatibility](#compatibility-with-existing-clients)).

## Workstreams

| # | Workstream | General case | Frame Perfect patch it replaces |
| --- | --- | --- | --- |
| W1 | Send the frames skipped when the input delay goes up | `ggpo_set_frame_delay` mid-match stops the sender in an `ASSERT` or desynchronizes the peers, for any game | 9 |
| W2 | Disconnect before any input | A crash any game can hit; planned separately in [no_input_disconnect](../2026-11-26-no_input_disconnect/PRD.md) (#43) | none (known crash) |
| W3 | Diagnostic handler for assertions and non-fatal network events | A library must not end a game with no record; headless servers have no message box | 3, and the logging half of 6 |
| W4 | SyncTest mismatches as results; per-frame logs opt-in | Determinism testing needs a count, not a dialog per mismatch; two files per frame fill disks | 4 |
| W5 | Graceful close | The peer sees the player leave at once instead of after the timeout | 5 |
| W6 | Application messages | Chat, rematch and ready requests, emotes and version handshakes without a server and without touching the simulation | 7 |
| W7 | Release packaging for older systems | Linux games ship to Ubuntu 22.04, Debian 12 and SteamOS; Android games build with LTS NDKs | packaging |
| W8 | Windows receive loop survives "port unreachable" | A peer that just quit should not cost the next poll | the socket half of 6 |

## Success and constraints

| Contract | Baseline (`v1.0.0`) | Target | Validation |
| --- | --- | --- | --- |
| Delay increase mid-match | `ASSERT` in `udp_proto.cpp` on the sender, or the peers desynchronize | Session continues, same checksums | Two-peer contract raising the delay at a fixed frame |
| Assertion reporting | `MessageBoxA` (Windows) or `stderr`, then `exit(0)` | The handler gets the text first and may skip the Windows message box; the POSIX `stderr` line is always written; the process exits with `EXIT_FAILURE`; `ggpo.debugger.wait` stops a POSIX process for a debugger | Negative contract with an installed handler; native contracts checking exit status, `stderr` and the stop |
| Non-fatal diagnostics | `Log` only | Dropped sends reach the handler, rate-limited | Contract with a failing socket |
| SyncTest mismatch | Reported through `AssertFailed` (a blocking `MessageBoxA` on Windows, `stderr` elsewhere); the session continues | Reported through the diagnostic handler, counted and queryable; the session continues | SyncTest contract with a forced mismatch |
| SyncTest logs | Two files per frame, always | Off unless enabled | File-count check |
| Close | Peer waits for the disconnect timeout | Peer gets `DISCONNECTED_FROM_PEER` within one poll interval | Two-peer contract timing the event |
| App messages | None | Send/poll per player, off by default, wire-compatible with Frame Perfect's type 8 | Wire vectors, loopback contract, "nothing on the wire when off" |
| Linux package | Ceiling 2.39 (needs 2.38) | Ceiling 2.35 | Symbol audit in the release job |
| Android package | Built with the runner's latest NDK | Pinned NDK, recorded in the package | Audit plus a consumer build with the LTS NDK |
| Wire types 0–7 | — | Unchanged | Existing wire vectors |
| Public surface | — | Additive only; exports baselines extended | ABI and export checks |
| Existing tests | — | Kept; new cases added, none rewritten | Diff review |

## Compatibility with existing clients

Frame Perfect clients in players' hands run the vendored GGPO with patches 5,
7 and 9. Mixed sessions (a `v1.1.0` client against one of those) must work:

- Message types 0–7 are byte-identical between the two (verified by diffing
  `udp_msg.h`, both packed with `#pragma pack(1)`).
- W1 must send exactly what patch 9 sends (the padded inputs between the last
  sent frame and the new one), or a new client raising its delay crashes an
  old one.
- W5 must use the existing `disconnect_requested` bit the same way patch 5
  does, so either side sees the other leave at once.
- W6 must use message type 8 with patch 7's layout (`uint8`, `uint16`,
  `uint16` length, up to 640 bytes), so chat crosses versions. Since an
  unpatched GGPO ends the process on an unknown type, the library never sends
  type 8 to a peer unless the game enabled it for that player; Frame Perfect
  enables it when its lobby says both sides support chat, as it does today.

```mermaid
flowchart LR
    New["v1.1.0 client"] <-->|"types 0–7: identical bytes"| Old["Frame Perfect client<br/>(vendored, patches 5, 7, 9)"]
    New -->|"W1 padded inputs = patch 9"| Old
    New -->|"W5 disconnect_requested = patch 5"| Old
    New -->|"W6 type 8 = patch 7,<br/>only once enabled for that player"| Old
```

## Decisions

Decided on 2026-12-14, each as recommended in the
[technical plan](TECH_PLAN.md#decisions).

The questions are listed here; each recommendation and the owner's decision
are in the [technical plan](TECH_PLAN.md#decisions).

- D1: may the diagnostic handler suppress the default assertion UI, and does
  the process still exit after an assertion? Revised on 2026-12-20: the
  handler suppresses only blocking UI, the exit status becomes
  `EXIT_FAILURE`, and POSIX gets an opt-in debugger stop.
- D2: SyncTest default on mismatch. Revised on 2026-12-14: `master` does not
  end the process (M0-T03), so the default stays "report and continue" and no
  option is added.
- D3: how per-frame SyncTest logs are enabled.
- D4: graceful close inside `ggpo_close_session`, or a separate call?
- D5: application-message delivery: poll or event callback?
- D6: lowering the Linux package's glibc ceiling from 2.39 (the Linux support
  plan) to 2.35.
- D7: the pinned Android NDK (the Android support plan's intent, never
  applied) and the minimum one consumers may use; API 21 stays.

## Out of scope

- Frame Perfect's own code (its bridge, chat delivery, lobby and relay); it
  migrates in its own plan once `v1.1.0` is released.
- A handshake that negotiates application messages between two ggpo-next
  peers automatically. The per-player enable covers every known case; a
  negotiated mode can be added later without changing the wire format.
- Spectator sessions and SyncTest sessions carrying application messages.

## Downstream

Frame Perfect migrates to the released packages after `v1.1.0`, keeps its
behavior, and runs its suite against both builds (bundled and ggpo-next) with
mixed-version pairs.
