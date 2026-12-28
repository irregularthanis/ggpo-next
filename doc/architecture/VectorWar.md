# Vector War sample application

## Contents

- [Purpose and boundaries](#purpose-and-boundaries)
- [Component map](#component-map)
- [Build and launch](#build-and-launch)
- [1. Process startup](#1-process-startup)
- [2. Session and callback setup](#2-session-and-callback-setup)
- [3. Player registration and synchronization](#3-player-registration-and-synchronization)
- [4. Normal frame](#4-normal-frame)
- [5. Rollback frame](#5-rollback-frame)
- [6. State ownership](#6-state-ownership)
- [7. Simulation](#7-simulation)
- [8. Rendering and diagnostics](#8-rendering-and-diagnostics)
- [9. Spectators](#9-spectators)
- [10. Shutdown](#10-shutdown)
- [Headless application contract](#headless-application-contract)
- [Internet play](#internet-play)
  - [Start screen](#start-screen)
  - [Legend](#legend)
- [Interactive platform frontends](#interactive-platform-frontends)
- [End-to-end two-player example](#end-to-end-two-player-example)
- [What the sample demonstrates](#what-the-sample-demonstrates)
- [Sample limitations](#sample-limitations)

## Purpose and boundaries

Vector War is GGPO's reference game integration under
[`src/apps/vectorwar`](../../src/apps/vectorwar). It is a small deterministic
four-ship simulation with a portable application core and Windows (Win32/GDI),
Linux (SDL2), Android (SDL2/touch) and macOS (SDL2, `VectorWar.app`) hosts. It demonstrates how
an application owns game state and presentation while GGPO owns input prediction,
network synchronization, saved checkpoints, and rollback scheduling.

It is not part of the public API. The reusable contract is
[`ggponet.h`](../../src/include/ggponet.h); Vector War is one concrete consumer.
Every participant runs the same executable and connects directly to the other
peers in a full mesh; there is no authoritative server. Spectators receive
confirmed inputs from one serving peer.

## Component map

```mermaid
flowchart TD
    Main["main.cpp<br/>(Win32)<br/>sdl_main.cpp<br/>(Linux)<br/>headless_<br/>main.cpp<br/>process and<br/>60 Hz loop"]
    Platform["Win32 / SDL /<br/>Headless<br/>VectorWarHost<br/>window, input,<br/>clock and<br/>diagnostics"]
    Host["VectorWarCore<br/>portable GGPO<br/>integration"]
    Game["GameState<br/>deterministic<br/>simulation"]
    NonGame["NonGameState<br/>connection and<br/>UI data"]
    Renderer["GDIRenderer /<br/>SDLVectorWar<br/>Renderer<br/>presentation<br/>only"]
    Perf["GGPO perf<br/>monitor<br/>network<br/>statistics"]
    API["ggponet.h<br/>public API"]
    Session["GGPOSession<br/>P2P,<br/>spectator,<br/>or SyncTest"]

    Main --> Platform --> Host
    Host --> Game
    Host --> NonGame
    Host --> Renderer
    Host --> Perf
    Host <--> API
    API <--> Session
    Renderer --> Game
    Renderer --> NonGame
    Perf --> API
```

| Piece | Responsibility | Source |
| --- | --- | --- |
| Process host (Windows) | Window, command line, Winsock, message loop, frame schedule | [`main.cpp`](../../src/apps/vectorwar/main.cpp), [`win32_host.cpp`](../../src/apps/vectorwar/win32_host.cpp) |
| Process host (Linux) | SDL window, command line, event loop, frame schedule | [`sdl_main.cpp`](../../src/apps/vectorwar/sdl_main.cpp), [`sdl_host.cpp`](../../src/apps/vectorwar/sdl_host.cpp) |
| Process host (Android) | SDLActivity lifecycle, intent arguments, touch input, frame schedule | [`VectorWarActivity.java`](../../src/apps/vectorwar/android/app/src/main/java/org/ggponext/vectorwar/VectorWarActivity.java), [`sdl_main.cpp`](../../src/apps/vectorwar/sdl_main.cpp), [`sdl_touch_controls.h`](../../src/apps/vectorwar/sdl_touch_controls.h) |
| Process host (headless) | Renderer-free E2E fixture with run identity and reports | [`headless_main.cpp`](../../src/apps/vectorwar/headless_main.cpp), [`headless_host.cpp`](../../src/apps/vectorwar/headless_host.cpp) |
| Host contract | Bounds, input, renderer creation, clock, sleep, and diagnostics | [`vectorwar_host.h`](../../src/apps/vectorwar/vectorwar_host.h) |
| GGPO adapter | Session lifecycle, callbacks, input submission, simulation/render split | [`vectorwar.cpp`](../../src/apps/vectorwar/vectorwar.cpp), [`vectorwar.h`](../../src/apps/vectorwar/vectorwar.h) |
| Deterministic state | Frame, platform-neutral arena bounds, ships, bullets, health, score | [`gamestate.h`](../../src/apps/vectorwar/gamestate.h), [`gamestate.cpp`](../../src/apps/vectorwar/gamestate.cpp) |
| Non-rollback state | Player handles, connection progress, timeouts, displayed checksums | [`nongamestate.h`](../../src/apps/vectorwar/nongamestate.h) |
| Rendering | Draw current simulation and connection state | [`renderer.h`](../../src/apps/vectorwar/renderer.h), [`gdi_renderer.cpp`](../../src/apps/vectorwar/gdi_renderer.cpp), [`sdl_renderer.cpp`](../../src/apps/vectorwar/sdl_renderer.cpp) |
| Network monitor | Display ping, bandwidth, queues, and frame advantage | [`ggpo_perfmon.cpp`](../../src/apps/vectorwar/ggpo_perfmon.cpp) |

## Build and launch

[`src/apps/vectorwar/CMakeLists.txt`](../../src/apps/vectorwar/CMakeLists.txt)
builds portable `VectorWarCore` and the `VectorWarHeadless` fixture whenever
`GGPO_BUILD_VECTORWAR` is enabled. `GGPO_BUILD_VECTORWAR_GUI=OFF` keeps those
portable targets while skipping SDL2 discovery and the interactive frontend.
The `VectorWar` GUI executable is built from
the same core with the Win32 host on Windows and with the SDL2 host on Linux
(SDL2 development files are required) and macOS. On macOS it is an app bundle,
`VectorWar.app`, statically linked with the pinned SDL2 that
[`build_sdl2.sh`](../../scripts/macos/build_sdl2.sh) builds (universal,
macOS 11); pass its prefix in `CMAKE_PREFIX_PATH`. Android's Gradle project calls the same
CMake graph and packages the SDL frontend for all supported ABIs. The SDK's Windows platform layer carries
`winmm` and `ws2_32` transitively.

Both GUIs accept the same command line, parsed by
[`wWinMain`](../../src/apps/vectorwar/main.cpp) on Windows and
[`main`](../../src/apps/vectorwar/sdl_main.cpp) on Linux:

```text
VectorWar <local-port> <player-count> \
  ('local' | <remote-ip>:<remote-port>)* \
  [<spectator-ip>:<spectator-port> ...]
VectorWar <local-port> <player-count> spectate <host-ip>:<host-port>
```

The player count is 1 to 4 and at most 32 spectators follow, GGPO's limits;
since 1.1.0 both frontends reject more (the Win32 one used to accept any
count and wrote past its four ships). Since the fourth audit pass both share
one parser ([`vw_start_form`](../../src/apps/vectorwar/vw_start_form.h)):
ports are 1 to 65535 (70000 used to wrap to 4464), `spectate` matches in any
case on Windows too, and the Win32 build spectates 3- and 4-player sessions,
which it used to refuse.

The Linux binary also accepts `--frontend-smoke`, which opens and closes the SDL
window/renderer (used in CI with `SDL_VIDEODRIVER=dummy`).

Repository scripts provide complete topologies on Windows; on Linux run the
equivalent commands in separate terminals (see the
[Developer Guide](../DeveloperGuide.md)):

| Script | Processes |
| --- | --- |
| [`start_vectorwar_2p.cmd`](../../bin/start_vectorwar_2p.cmd) | Two peers on ports 7000 and 7001 |
| [`start_vectorwar_3p.cmd`](../../bin/start_vectorwar_3p.cmd) | Three fully connected peers |
| [`start_vectorwar_4p.cmd`](../../bin/start_vectorwar_4p.cmd) | Four fully connected peers |
| [`start_vectorwar_2p_4s.cmd`](../../bin/start_vectorwar_2p_4s.cmd) | Two players and four spectators served by one peer |

## 1. Process startup

[`wWinMain`](../../src/apps/vectorwar/main.cpp) performs the platform work on
Windows (the steps below); [`sdl_main.cpp`](../../src/apps/vectorwar/sdl_main.cpp)
follows the same sequence on Linux with an SDL window and no Winsock step:

1. Create the 640×480 Win32 window.
2. Start Winsock with `WSAStartup`.
3. Parse local port, player count, player endpoints, and optional spectators.
4. Select participating-peer or spectator initialization.
5. Run the message/frame loop.
6. Close the GGPO session, Winsock, renderer, and window.

```mermaid
flowchart TD
    Entry["wWinMain"]
    Window["CreateMain<br/>Window"]
    Sockets["WSAStartup"]
    Parse["Parse<br/>players and<br/>endpoints"]
    Mode{"spectate<br/>argument?"}
    Player["VectorWar_<br/>Init"]
    Spectator["VectorWar_<br/>InitSpectator"]
    Loop["RunMain<br/>Loop"]
    Exit["VectorWar_Exit<br/>and WSACleanup"]

    Entry --> Window --> Sockets --> Parse --> Mode
    Mode -->|"no"| Player --> Loop
    Mode -->|"yes"| Spectator --> Loop
    Loop --> Exit
```

[`RunMainLoop`](../../src/apps/vectorwar/main.cpp) drains Win32 messages (SDL
events on Linux), gives remaining time to `VectorWar_Idle`, and targets one game
frame every 16 ms.

## 2. Session and callback setup

[`VectorWar_Init`](../../src/apps/vectorwar/vectorwar.cpp) constructs three
application-owned objects:

- global `GameState gs`, initialized for the requested players;
- global `NonGameState ngs`, used only by UI/connection handling;
- a `GDIRenderer`, which reads both structures.

It then fills every [`GGPOSessionCallbacks`](../../src/include/ggponet.h) slot:

| Callback | Vector War function | Behavior |
| --- | --- | --- |
| `begin_game` | `vw_begin_game_callback` | Deprecated no-op returning success |
| `advance_frame` | `vw_advance_frame_callback` | Replays one deterministic frame using GGPO inputs |
| `load_game_state` | `vw_load_game_state_callback` | Copies a checkpoint over `gs` |
| `save_game_state` | `vw_save_game_state_callback` | Copies `gs`, allocates its buffer, and computes Fletcher-32 |
| `free_buffer` | `vw_free_buffer` | Frees a saved-state allocation |
| `on_event` | `vw_on_event_callback` | Updates `ngs` connection/UI state |
| `log_game_state` | `vw_log_game_state` | Writes a readable state dump for SyncTest |

Normal builds call `ggpo_start_session`. Defining `SYNC_TEST` switches the same
integration to `ggpo_start_synctest`, demonstrating that the simulation callbacks
are independent of the session backend.

## 3. Player registration and synchronization

After session creation, `VectorWar_Init` sets disconnect thresholds and calls
`ggpo_add_player()` for every player and spectator. Local players receive a
two-frame input delay through `ggpo_set_frame_delay`; the constant is declared in
[`vectorwar.h`](../../src/apps/vectorwar/vectorwar.h).

Remote endpoints exchange handshake messages. GGPO delivers progress through
[`vw_on_event_callback`](../../src/apps/vectorwar/vectorwar.cpp), which changes
only `NonGameState`:

```mermaid
stateDiagram-v2
    [*] --> Connecting
    Connecting --> Synchronizing: peer<br/>connected
    Synchronizing --> Running: all peers<br/>synchronized
    Running --> Disconnecting: packet<br/>interruption
    Disconnecting --> Running: packets<br/>resume
    Disconnecting --> Disconnected: timeout<br/>expires
```

The renderer shows these values, but they are deliberately excluded from saved
simulation state.

## 4. Normal frame

[`VectorWar_RunFrame`](../../src/apps/vectorwar/vectorwar.cpp) is the central
integration example:

```mermaid
sequenceDiagram
    participant MainLoop as Host<br/>frame loop
    participant VW as Vector War<br/>adapter
    participant GGPO as GGPO<br/>session
    participant GS as GameState
    participant Draw as Renderer

    MainLoop->>VW: VectorWar_<br/>RunFrame()
    VW->>VW: host reads<br/>local input
    VW->>GGPO: ggpo_add_<br/>local_input()
    VW->>GGPO: ggpo_<br/>synchronize_<br/>input()
    GGPO-->>VW: all player<br/>inputs and<br/>disconnect<br/>flags
    VW->>GS: Update(inputs,<br/>disconnect_<br/>flags)
    VW->>GGPO: ggpo_<br/>advance_<br/>frame()
    VW->>Draw: Draw(gs, ngs)
```

If either input call fails, the simulation does not advance. Rendering still
draws the current state. `VectorWar_Idle()` separately calls `ggpo_idle()` with
the time remaining before the next scheduled frame.

The essential integration is:

```cpp
result = ggpo_add_local_input(ggpo, ngs.local_player_handle,
                              &input, sizeof(input));
if (GGPO_SUCCEEDED(result)) {
    result = ggpo_synchronize_input(ggpo, inputs, sizeof(inputs),
                                    &disconnect_flags);
    if (GGPO_SUCCEEDED(result)) {
        VectorWar_AdvanceFrame(inputs, disconnect_flags);
    }
}
VectorWar_DrawCurrentFrame();
```

## 5. Rollback frame

GGPO invokes `vw_advance_frame_callback` when corrected remote input requires
replay. The callback does not read the keyboard or render:

```mermaid
sequenceDiagram
    participant Sync as GGPO Sync
    participant CB as vw_advance_<br/>frame_callback
    participant API as GGPO API
    participant GS as GameState

    Sync->>CB: advance_<br/>frame(0)
    CB->>API: ggpo_<br/>synchronize_<br/>input()
    API-->>CB: historical<br/>corrected<br/>inputs
    CB->>GS: VectorWar_<br/>AdvanceFrame()
    GS->>API: ggpo_<br/>advance_<br/>frame()
```

`VectorWar_AdvanceFrame` updates the simulation and calls `ggpo_advance_frame`
for both normal and replayed frames. Only the outer normal loop calls
`VectorWar_DrawCurrentFrame`, keeping presentation outside rollback.

## 6. State ownership

The sample makes the rollback boundary explicit:

| State | Rolled back? | Why |
| --- | ---: | --- |
| `GameState::_framenumber` | Yes | Determines simulation time |
| Arena bounds | Yes | Affect collision and movement |
| Ships, health, velocity, cooldown, score | Yes | Affect future outcomes |
| Bullets and their position/velocity | Yes | Affect future collisions |
| Player handles and connection progress | No | GGPO/host metadata, not simulation |
| Current network timeout display | No | Presentation of connection state |
| Renderer and window resources | No | Derived presentation resources |
| Performance monitor | No | Diagnostic data only |

[`vw_save_game_state_callback`](../../src/apps/vectorwar/vectorwar.cpp) serializes
the complete `GameState` with `memcpy`. [`vw_load_game_state_callback`](../../src/apps/vectorwar/vectorwar.cpp)
restores it the same way. This is safe for this sample because `GameState` contains
fixed arrays and values rather than owning pointers.

The host converts its window client area (Win32 client rectangle or SDL
window size) into explicit
[`VectorWarBounds`](../../src/apps/vectorwar/gamestate.h) before initialization,
so rollback state no longer contains `HWND` or `RECT`. The portable
[`VectorWarCanonicalChecksum`](../../src/apps/vectorwar/state_contract.cpp)
provides a padding-independent test representation; GGPO's current save/load
callback still copies the complete in-process state.

## 7. Simulation

[`GameState::Update`](../../src/apps/vectorwar/gamestate.cpp) increments the frame
and processes every ship in stable index order. Connected players use the
frame's synchronized input bit mask. Disconnected players use deterministic
`GetShipAI` behavior.

```mermaid
flowchart TD
    Frame["Increment<br/>frame"]
    Ship["For each ship<br/>in index order"]
    Connected{"Disconnected<br/>flag set?"}
    Input["Parse<br/>synchronized<br/>input bits"]
    AI["Generate<br/>deterministic<br/>AI input"]
    Move["Update heading<br/>and velocity"]
    Bullets["Spawn and<br/>move bullets"]
    Collide["Resolve bounds<br/>and ship hits"]
    Cooldown["Decrement<br/>cooldown"]

    Frame --> Ship --> Connected
    Connected -->|"no"| Input --> Move
    Connected -->|"yes"| AI --> Move
    Move --> Bullets --> Collide --> Cooldown --> Ship
```

Input bits are declared in [`VectorWarInputs`](../../src/apps/vectorwar/vectorwar.h):
thrust, brake, left/right rotation, fire, and an unused bomb bit.

## 8. Rendering and diagnostics

[`Renderer`](../../src/apps/vectorwar/renderer.h) receives `GameState` and
`NonGameState` by reference and must not advance either. On Windows,
[`GDIRenderer`](../../src/apps/vectorwar/gdi_renderer.cpp) draws ships, bullets,
connection status, checksums, and text into the Win32 window. On Linux,
[`SDLVectorWarRenderer`](../../src/apps/vectorwar/sdl_renderer.cpp) draws the
same scene into an SDL window. Both draw the player [legend](#legend); SDL
text uses an embedded public-domain 8x8 font
([`vw_bitmap_font.h`](../../src/apps/vectorwar/vw_bitmap_font.h)).

`VectorWar_AdvanceFrame` computes a checksum after each simulation step and stores
it in `ngs` for display. This displayed checksum is diagnostic state; the saved
state checksum returned to GGPO is calculated directly from the serialized
`GameState` in `vw_save_game_state_callback`.

Pressing `P` toggles the separate performance monitor, which calls
`ggpo_get_network_stats()` for remote handles. Function keys disconnect players;
Escape exits. These controls are handled by
[`MainWindowProc`](../../src/apps/vectorwar/main.cpp).

## 9. Spectators

A spectator process selects `VectorWar_InitSpectator`, creates the same local
`GameState` and callback table, and starts `ggpo_start_spectating()` instead of a
peer session. The host peer forwards only confirmed composite inputs. The
spectator buffers those inputs and advances the same deterministic simulation,
so no game-state snapshots are streamed.

```mermaid
flowchart LR
    P1["Player peer 1"]
    P2["Player peer 2"]
    Confirm["Minimum<br/>confirmed<br/>frame"]
    Stream["Confirmed<br/>composite<br/>inputs"]
    Spectator["Spectator<br/>Backend"]
    Sim["Local<br/>Vector War<br/>simulation"]

    P1 --> Confirm
    P2 --> Confirm
    Confirm --> Stream --> Spectator --> Sim
```

The four-spectator topology is executable through
[`start_vectorwar_2p_4s.cmd`](../../bin/start_vectorwar_2p_4s.cmd).

## 10. Shutdown

[`VectorWar_Exit`](../../src/apps/vectorwar/vectorwar.cpp) clears game and
non-game state, closes the GGPO session, and deletes the renderer. `wWinMain`
then calls `WSACleanup` and destroys the window. `ggpo_close_session()` is the
operation that deletes the selected backend and releases its saved states,
queues, endpoints, and socket.

## Headless application contract

[`VectorWarHeadless`](../../src/apps/vectorwar/headless_main.cpp) uses the same
`VectorWarCore`, GGPO callbacks, native UDP session, and frame functions as the
interactive host. [`HeadlessVectorWarHost`](../../src/apps/vectorwar/headless_host.cpp)
supplies fixed bounds, frame-indexed input, monotonic time, and no renderer.

The local fixture launches two processes for 180 frames, forces a bounded input
delay to exercise rollback, and requires canonical checksum `b3381958` on both
peers. See the [testing contract](Testing.md#vector-war-application-loopback).

The [native cross-host workflow](../../.github/workflows/cross-platform-e2e.yml)
runs the same executable for Linux↔Linux, Windows↔Windows, Linux↔Windows, and
Windows↔Linux. It adds run/scenario/platform identity and a completion barrier:
both peers continue pumping GGPO until their corrected frame-180 checksums match
the frozen Vector War oracle, then the coordinator permits clean shutdown.
`GGPO_SMOKE_READY_FILE` is the peer's "ready" signal and
`GGPO_SMOKE_FINALIZE_FILE` the coordinator's release. In a matchmade session
the ready file exists only while the player's own paths are settled (every
peer on direct, or relay-only), and always after 10 s; a direct session is
always settled. The ready file is rewritten only when its frame or checksum
changes, and a failed write is retried; writes failing for 2 s end the run
with "cannot write the ready file". Before 1.1.0 it was rewritten every
millisecond and the first failure exited 1 without a message, which matches
the Windows flake seen on #73 and #81 (player 2 exited 1 after the match with
no output). Ports are 1 to 65535.
Runner address discovery (ephemeral Tailscale nodes and a run-scoped GitHub
Deployment record) is described in
[Native cross-platform qualification](CrossPlatformTesting.md#address-discovery).

After a production infrastructure apply, the
[public multi-platform workflow](../../.github/workflows/public-multiplatform-game.yml)
runs Linux, Windows/MSVC, Android and macOS headless peers in one four-player lobby
through the DuckDNS name. It forces every pair through the OCI relay, then requires
all four peers to reach frame 180 with equal state and rollback evidence. See the
[testing contract](Testing.md#public-multi-platform-game).

## Internet play

Besides direct `IP:PORT` play, Vector War can join a lobby on the matchmaking
server and play 2 to 4 players across routers, using hole punching with the
relay as a live fallback. GGPO is unchanged: a path proxy owns the public
socket and GGPO sees each remote player at a loopback endpoint. The design,
protocol and safety rules are in [Matchmaking](Matchmaking.md).

Every frontend accepts it on the command line (Windows, Linux, macOS and
Android, where Android passes the same words through the launcher's arguments):

```text
VectorWar --matchmaking HOST[:PORT] PLAYERS [LOBBY] LOCAL_PORT [--relay-only]
```

`HOST` is the server (port 7100 by default), `PLAYERS` the group size 2-4,
`LOBBY` an optional code of up to 8 letters or digits shared by friends, and
`LOCAL_PORT` the public UDP port (0 picks any). The window opens once the group
is complete. If GGPO's `RUNNING` event has not come 15 s later, because a
matched player left before connecting, the game closes with "The other players
did not connect within 15 seconds; they may have left the match." and exits
with status 1 (since the fifth audit pass; GGPO has no timeout while
synchronizing, so the window used to wait until closed). Direct play keeps
waiting, since the other player may start later. All frontends share
[`matchmade.cpp`](../../src/apps/vectorwar/matchmade.cpp): resolve, matchmake,
start the path proxy, and build GGPO's player list.

The headless fixture exposes it for tests:

```text
VectorWarHeadless --matchmaking HOST:PORT PLAYERS LOBBY|- FRAMES RESULT.json [--relay-only]
```

It matchmakes through `VectorWarNet`, binds GGPO on a free local port, runs the
same session loop as the direct form, and prints one `vectorwar-path:` line per
peer with its route and round-trip times. `vectorwar_matchmaking_loopback`
plays 2, 3 and 4 players this way (every pair direct) and 2 players relay-only.
Every peer in a group must agree; the portable two-player frame-180 oracle is
the frozen checksum `b3381958`. Its players run under the completion barrier
and leave together once all are settled: without it, players that finished
first left while another was still recovering from a fallback, which then
could only report the relay (macOS, 2026-12-20). A stall round freezes one of
3 players for 1.5 s to cause exactly that, and every pair must recover.
The test starts its server only on checked free ports and lets players in
once the server listens; before, a taken relay port could stop the server and
players failed with "matchmaking server unreachable" (macOS Intel,
2026-12-20).

### Start screen

Run without arguments, every client shows the same start screen: direct
`IP:PORT` (two players; you choose player 1 or 2) or **Matchmaking** with a
server, 2 to 4 players and an optional lobby code. The local UDP port is shared
by both.

| Platform | Start screen |
| --- | --- |
| Windows | The `IDD_START` dialog in [`VectorWar.rc`](../../src/apps/vectorwar/VectorWar.rc), driven by [`win32_start_dialog.cpp`](../../src/apps/vectorwar/win32_start_dialog.cpp) |
| Linux | An SDL form drawn with the embedded 8x8 font, [`sdl_start_screen.cpp`](../../src/apps/vectorwar/sdl_start_screen.cpp); Tab, Enter, Esc and the mouse |
| Android | [`LauncherActivity`](../../src/apps/vectorwar/android/app/src/main/java/org/ggponext/vectorwar/LauncherActivity.java): the direct fields as before, plus server, players, lobby and **Matchmaking** |

Each screen turns its fields into the command-line arguments
([`vw_start_form.cpp`](../../src/apps/vectorwar/vw_start_form.cpp); on Android
[`StartArgs.java`](../../src/apps/vectorwar/android/app/src/main/java/org/ggponext/vectorwar/StartArgs.java)),
so a start-screen session starts exactly like the command line. While the
lobby fills the screen shows "Waiting for players... 2 of 4" and **Cancel**
(Esc; Back on Android), which works at every step and tells the server the
player left. Failures say what happened: "matchmaking server unreachable" (no
answer within 5 s), "the matchmaking server is full, try again later", "the
server speaks another protocol version", "the server matched a group of
another size", "could not reach the relay", and a timeout that says when the
server was rate limiting
([Matchmaking: Protocol](Matchmaking.md#protocol)). In the SDL frontend `--matchmaking`
from the command line or the Android launcher shows the same progress screen,
and on Android a failure stays on screen until Back.

The default server is a build setting:
`-DGGPO_VECTORWAR_MATCHMAKING_HOST=name.duckdns.org` (CMake) or
`-PmatchmakingHost=name.duckdns.org` (the APK); empty in a plain source build.
Release builds on every platform set it to the public server, the repository
variable `DUCKDNS_SUBDOMAIN` + `.duckdns.org`, so players only press Play; the
field stays editable.

### Legend

A legend in the top-left corner has one row per player: a swatch in that
player's ship color, then `P1 Windows (you)`, `P2 Android direct`,
`P3 Linux relay`. Platforms come from `MATCH`; in direct play only your own
platform is known and peers show `unknown`. Routes come from the path proxy
and refresh every frame. Colors come from one table per renderer
([`vw_player_colors.h`](../../src/apps/vectorwar/vw_player_colors.h)) shared
with the ships. The legend lives in `NonGameState`, so it never affects saved
state or checksums ([`vw_legend.cpp`](../../src/apps/vectorwar/vw_legend.cpp)).
On Windows the performance monitor uses the same proxy snapshot to show each
remote player's active route, active RTT, and relay RTT; it does not infer the
path from GGPO's aggregate ping.

## Interactive platform frontends

Windows retains the native Win32/GDI frontend in [`main.cpp`](../../src/apps/vectorwar/main.cpp)
and [`win32_host.cpp`](../../src/apps/vectorwar/win32_host.cpp). Linux uses the
SDL2 event loop and renderer in [`sdl_main.cpp`](../../src/apps/vectorwar/sdl_main.cpp),
[`sdl_host.cpp`](../../src/apps/vectorwar/sdl_host.cpp), and
[`sdl_renderer.cpp`](../../src/apps/vectorwar/sdl_renderer.cpp). Both select the
same `VectorWarCore`, GGPO callbacks, rollback state, controls, and topology.

```mermaid
flowchart TD
    subgraph Windows["Windows:<br/>VectorWar.exe"]
        WinMain["main.cpp<br/>wWinMain and<br/>Win32 message<br/>loop"]
        WinHost["Win32VectorWar<br/>Host<br/>win32_host.cpp"]
        GDI["GDIRenderer<br/>gdi_renderer.cpp"]
        WinMain --> WinHost --> GDI
    end
    subgraph Linux["Linux: vectorwar"]
        SdlMain["sdl_main.cpp<br/>main and<br/>SDL event loop"]
        SdlHost["SDLVectorWarHost<br/>sdl_host.cpp"]
        SdlDraw["SDLVectorWar<br/>Renderer<br/>sdl_renderer.cpp"]
        SdlMain --> SdlHost --> SdlDraw
    end
    Contract["VectorWarHost<br/>contract<br/>bounds, input,<br/>renderer,<br/>clock, sleep,<br/>diagnostics"]
    Core["VectorWarCore<br/>session,<br/>callbacks,<br/>rollback state,<br/>simulation"]
    GGPO["GGPO SDK<br/>ggponet.h"]

    WinHost -->|"implements"| Contract
    SdlHost -->|"implements"| Contract
    Contract --> Core --> GGPO
```

The Linux frontend draws ships, bullets, player colors, and health, and maps
the same arrow, `D`, `S`, function-key, and Escape controls. Connection status
is exposed in the window title. Its `--frontend-smoke` mode creates and tears
down the real SDL window/renderer using SDL's dummy video driver, allowing CI
to verify the GUI lifecycle without a desktop session.

Android uses the same SDL host and renderer, with `SDLActivity` providing the
native window and lifecycle. [`sdl_touch_controls.h`](../../src/apps/vectorwar/sdl_touch_controls.h)
maps screen regions to the existing steering, fire, and bomb input bits; it
does not change the deterministic simulation or GGPO callback contract.

macOS uses the same SDL host and renderer as Linux, built as
`VectorWar.app`. It is unsigned, so the first launch must be approved: on
macOS 15 and later with Open Anyway in System Settings → Privacy & Security,
on macOS 11–14 with right-click → Open. macOS also asks once whether the app may accept incoming connections: direct
and hole-punched play need that, relay play does not.

Release tags attach standalone GUI archives for Windows x64/x86 and Linux
x86-64, one multi-ABI Android APK, and a macOS `.dmg` alongside the SDK
packages. The Linux executable requires the distribution SDL2 runtime; the APK
and the macOS app include SDL2.

## End-to-end two-player example

[`start_vectorwar_2p.cmd`](../../bin/start_vectorwar_2p.cmd) creates:

```text
Process A: local UDP 7000, player 1 local, player 2 at 127.0.0.1:7001
Process B: local UDP 7001, player 1 at 127.0.0.1:7000, player 2 local
```

For frame 120:

1. A reads player 1's keyboard; B reads player 2's keyboard.
2. Each submits its local bit mask tagged for frame 120.
3. Each peer sends recent unacknowledged input history over UDP.
4. If the remote frame has not arrived, each predicts from the last input.
5. Each advances `GameState::Update` with the two input slots.
6. Each saves frame 121 and renders it.
7. If the late remote input differs, GGPO restores frame 120 and calls the
   rollback callback until frame 121 is reconstructed.
8. Matching deterministic inputs and state produce matching checksums.

## What the sample demonstrates

- A small, explicitly serializable deterministic state.
- Separation of rollback state from UI and network presentation state.
- One shared simulation function for normal and replay frames.
- No rendering during rollback replay.
- Local, remote, disconnected-AI, spectator, and SyncTest flows.
- Per-peer network statistics and connection lifecycle events.

## Sample limitations

- Interactive hosts are qualified on Windows (Win32/GDI), Linux and macOS
  (SDL2) and Android (SDL2 with touch controls); CI runs them on dummy or
  hidden displays, and real displays are checked by hand. iOS and other
  frontends are unsupported.
- The simulation retains native `double` internally, but canonical state uses
  explicit field encoding and the qualified 180-frame trace has a fixed oracle.
  Other traces still require their own cross-platform qualification.
- Raw `memcpy` serialization is not versioned and is unsuitable for pointers or
  dynamic containers.
- The sample uses a full peer mesh rather than an authoritative server; the
  matchmaking server only groups and relays players.
- Automated tests cover the application core, native GUI lifecycle, two
  native processes over loopback UDP, every ordered pair of the four
  platforms that build it (each also against itself) across two hosts, and a
  four-platform match through the deployed server; see
  [Testing](Testing.md).

Continue with the general [Runtime](Runtime.md), [Synchronization](Synchronization.md),
and [API reference](API.md).
