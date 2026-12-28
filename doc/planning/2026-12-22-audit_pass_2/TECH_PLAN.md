# TECH_PLAN — Second repository audit before 1.1.0

Status: Merged (#80, #81, #83–#94, 2026-12-22 to 2026-12-23)

[Product brief](PRD.md) · [Progress](PROGRESS.md)

## Contents

- [Design](#design)
- [Frame Perfect compatibility](#frame-perfect-compatibility)
- [Tests](#tests)
- [Decisions](#decisions)

## Design

One native stack, one draft per area, docs and planning first:

| PR | Milestone | Changes |
| --- | --- | --- |
| 1 | M0 | Planning trios (statuses, CI evidence, stale deploy design, a missing Decisions table), a ToC, and docs that were wrong regardless of the code changes |
| 2 | M1 | Library robustness (A1–A9), with tests and their docs |
| 2a | M6 | Follow-up to PR 2 from the third audit (F1–F10), off `master` |
| 3 | M2 | Build and release (B2–B6, G1–G13), off `master` |
| 4 | M3 | CI and the E2E harness (C1–C3, C5–C7) |
| 5 | M4 | Terraform placement (D1–D3) |
| 6 | M5 | Vector War, the matchmaking client and server (E1–E2, the third audit's sample and server items) |
| 7 | M7 | Fourth audit, library (L1–L4), off `master` |
| 8 | M8 | Fourth audit, build and CI, stacked on PR 7 |
| 9 | M9 | Fourth audit, samples and server, stacked on PR 8 |
| 10 | M10 | Fifth audit, every area, one draft off `master` |
| 11 | M11 | Sixth audit, every area, one draft off `master` |
| 12 | M12 | Review of #93's changes, one draft off `master` |

```mermaid
flowchart LR
    Audit["4 reviews,<br/>63 findings"] --> M0["PR 1: planning<br/>and docs"]
    M0 --> M1["PR 2: library"]
    M1 --> M2["PR 3: build<br/>and release"]
    M2 --> M3["PR 4: CI<br/>and E2E"]
    M3 --> M4["PR 5: infra"]
    M4 --> M5["PR 6: samples"]
    M5 --> M7["PR 7: library,<br/>fourth audit"]
    M7 --> M8["PR 8: build<br/>and CI"]
    M8 --> M9["PR 9: samples<br/>and server"]
    M9 --> M10["PR 10: fifth<br/>audit"]
    M10 --> M11["PR 11: sixth<br/>audit"]
    M11 --> M12["PR 12: review<br/>of #93"]
```

A doc fix that only becomes true with a later PR lands in that PR.

### M1: library robustness

| Case | 1.0.0 | Since 1.1.0 |
| --- | --- | --- |
| A spectator stops acknowledging (A1) | The host fails an assertion when its 64-frame history fills | The spectator's endpoint is disconnected once |
| A crafted or corrupt `Input` packet (A2) | Assertion, or a write past the input buffer | Dropped whole before it changes anything |
| Wrong-size or null input buffers (A3) | Assertion, short copy or a read past the buffer | `INVALID_REQUEST`, checked first |
| `num_players` outside 1–4 (A4) | Accepted; 5 or more overrun 4-entry arrays such as the connect status, and 0 divides by zero in the app-message poll | `INVALID_REQUEST`, `*session` set to `NULL` |
| SyncTest `frames` outside 1–9 (A5) | Accepted; more saved states than are kept | `INVALID_REQUEST` |
| Protocol randomness (A6) | The C library's `rand()`, seeded only by the Windows DLL; the static library defines `DllMain` | GGPO's own generator; `DllMain` only in `GGPO.dll` |
| The host leaves a spectator (A7) | No goodbye, no timeout: the spectator waits forever | Goodbye on close; 5000 ms timeout, notice at 750 ms |
| A save that leaves no buffer, in SyncTest (A8) | Copy from `NULL` (crash) | Empty copy; loading that frame still stops at an assertion (D2) |
| Small fixes (A9) | Negative frame delay accepted; timers break at the clock wrap; a zero or negative countdown event; app messages to a departed player return `INVALID_PLAYER_HANDLE` after 5 s; a frame counted twice; leaked saved frames and held-back packet; a NULL log file written to | Rejected; elapsed-time comparisons; no event; `NOT_SYNCHRONIZED` and messages still delivered; counted once; freed; skipped |

```mermaid
flowchart LR
    Packet["Input packet"] --> Check{"size, bits,<br/>frame, status<br/>valid?"}
    Check -- no --> Drop["drop whole<br/>(no timer reset)"]
    Check -- yes --> Decode["decode and<br/>queue events"]
    Decode --> Backend{"input size<br/>= session's?"}
    Backend -- no --> Drop
    Backend -- yes --> Sync["rollback core"]
```

Nothing in the ABI changes: no exported function, structure or enum value is
added, removed or resized. The behavior changes are the return codes and
events in the table, each documented with "since 1.1.0".

### M6: packet handling follow-up

| Case | Before (1.0.0, or #81 where it differs) | Since 1.1.0 |
| --- | --- | --- |
| A peer disconnects player 3 and lowers its last frame (F1) | 1.0.0 kept the higher, stale frame; #81 dropped every such packet, so that peer's input stopped | A connected entry only moves forward; a disconnected one takes the lowest frame reported; the packet is used |
| First input frame (F2) | Any `start_frame`: 200 failed an assertion in the input queue; `0xFFFFFFFF` wrote a spectator's `_inputs[-1]` | 0 to `GGPO_MAX_FRAME_DELAY` (60), or the packet is dropped |
| Input size (F3) | Checked by the backend after the endpoint had moved on, so the next frame failed the backend's sequence assertion | Checked by the endpoint against the session's size before decoding |
| Input while synchronizing (F4) | Handed to a backend that had not started | Dropped; the peer resends it, as nothing is acked |
| 64 or more new frames in one packet (F5) | Event-queue assertion | Decoding stops 8 slots short; the ack asks for the rest |
| Noisy frames (F6) | `ASSERT(offset < MAX_COMPRESSED_BITS)` at three fully changing 18-byte frames | The packet carries what fits; the rest go in later packets |
| The 14th spectator of a two-player session (F7) | Poll-loop assertion (16 sinks) | `GGPO_MAX_SPECTATORS` (32) fit |
| `ggpo_set_frame_delay` (F8) | Any handle and any delay; a remote handle or a large delay failed an assertion later | `INVALID_PLAYER_HANDLE` for a remote player; `INVALID_REQUEST` above the session's maximum (default 30, `ggpo_set_max_frame_delay` up to 60) |
| SyncTest `ggpo_add_local_input(NULL)`; spectator frame below 0 (F9) | Dereference; negative index | `INVALID_REQUEST`; skipped |
| Docs and tests (F10) | Overclaims (Networking, SyncTest saves), app messages compared with a 1.0.0 that had none, stale links and comments, a split table; pass-regex tests blind to sanitizer reports; unknown test sections ran nothing | Corrected; `FAIL_REGULAR_EXPRESSION` on sanitizer reports; unknown sections fail |

```mermaid
flowchart LR
    Packet["Input packet"] --> Sync{"endpoint<br/>synchronized?"}
    Sync -- no --> Drop["drop<br/>(peer resends)"]
    Sync -- yes --> Check{"size = session's,<br/>bits valid, first<br/>frame 0-60?"}
    Check -- no --> Drop
    Check -- yes --> Status["merge connect<br/>status"]
    Status --> Decode{"event queue<br/>has room?"}
    Decode -- yes --> Queue["queue frame"] --> Decode
    Decode -- no --> Ack["ack what<br/>was queued"]
```

API: two constants (`GGPO_MAX_FRAME_DELAY`, `GGPO_DEFAULT_MAX_FRAME_DELAY`)
and one function (`ggpo_set_max_frame_delay`) are added; the export
baselines gain that symbol. No structure, enum value or packet layout
changes, so the ABI of existing functions and the wire format stay as they
are.

Known limit, documented rather than fixed: a peer that reports a disconnect
older than the rollback window still stops the others in the
synchronization layer's assertion, as in 1.0.0.

### M2: build and release

B1 (prerelease names for the Linux packages) is dropped: no prerelease tag
has ever been used (D11). G1–G13 are the third audit's build findings.

| Case | Before | Since 1.1.0 |
| --- | --- | --- |
| `ggpo_check` (B2) | Two test programs could still be linking when it ran CTest | Depends on every program the `tests` directory builds |
| MinGW zip (B3) | Wrapped in a folder named after the archive | Flat, like MSVC (D12) |
| DEB glibc minimum (B4) | Not declared | `dpkg-shlibdeps` declares it (`libc6 (>= 2.35)` for the release) |
| `GGPO_BUILD_SDK=OFF` (B5) | Configure failed | Vector War uses `find_package(GGPO)` (D13) |
| CMake 4 (B6) | `CMP0148` and `CMP0177` warnings | `FindPython3`; normalized install paths |
| Embedded with `add_subdirectory` (G1) | Rewrote the parent's build type, configuration types, install prefix, CTest and CPack; added its tests, Vector War, install rules and `ggpo_check` | Library only; `GGPO_BUILD_TESTS`, `GGPO_BUILD_VECTORWAR` and `GGPO_INSTALL` opt in; `GGPO::GGPO` documented (D14) |
| MSVC runtime (G2) | `/MD` forced in Release | `CMAKE_MSVC_RUNTIME_LIBRARY` (`CMP0091`); default still `/MD` |
| RPM on lib64 systems (G3) | `/usr/lib`, not on the loader's path | Packed with `GGPO_INSTALL_LIBDIR=lib64` (D15) |
| Android `CMAKE_PREFIX_PATH` (G4) | Documented, but the NDK re-roots searches | `GGPO_DIR` documented |
| `libGGPO.a` (G5) | Not PIC; no shared library could link it | `POSITION_INDEPENDENT_CODE` |
| `/GL`, `/GS-` (G6, G11) | Exact-toolset static library; no stack cookies | Both dropped (D16) |
| `BUILD_SHARED_LIBS` (G7) | Ignored after the first configure | A change resets both flavors |
| C-only consumers (G8) | Guide said CMake handles the C++ link | Needs `CXX` in `project()`, documented |
| ELF and Mach-O exports (G9) | About 290 internal symbols | Only `ggpo_*` (hidden visibility) (D17) |
| Package architecture (G10) | Hard-coded x86_64/amd64 | From the build machine; the audit checks the ELF machine |
| Debug and Release installs (G12) | Overwrite each other unannounced | Separate prefixes documented (D16) |
| Small fixes (G13) | Vector War zip's VC++ redistributable unmentioned; `set local`; installed README with repository-relative links | Documented; `setlocal`; absolute links to the release |

```mermaid
flowchart LR
    Top{"GGPO is the<br/>top-level project?"}
    Top -- yes --> Full["library, tests,<br/>Vector War, install,<br/>CPack, ggpo_check"]
    Top -- no --> Lib["library only<br/>(opt-in options)"]
    Full --> Pack["DEB: lib + libc6 dep<br/>RPM: lib64<br/>tar.gz: lib"]
```

API and ABI: no header declaration changes; `GGPO_API` now also marks
visibility on ELF and Mach-O. The shared library on those systems loses its
internal (never public) exports; the `ggpo_*` exports are unchanged, as the
export baselines show. The installed tree moves only in the RPM (`lib64`) and
the MinGW zip (one folder level less).

### M3: CI and the E2E harness

C1–C7 are the second audit's CI findings (C4 stays as is, D4); the rest are
the third audit's CI items. Its sanitizer, `ggpo_check`, embedding and
unknown-section findings were fixed in M6 and M2.

| Case | Before | Since 1.1.0 |
| --- | --- | --- |
| A failed listing in the rendezvous cleanup (C1) | Raised, and failed the required E2E check | Reported; the step has `continue-on-error` |
| Cleanup on a cancelled run (C2) | Checkout skipped, so the cleanup had no script | Checkout and cleanup run first, with `always()` |
| Matchmaking server changes (C3) | Ran Linux, NAT and Infrastructure only | Every platform lane too; `rendezvous.py` and the cleanup are in the Infrastructure push filter |
| Collect over the control channel (C5) | Socket timeout equal to the agent's 20 s wait | Socket waits 35 s |
| A failed `prepare` (C5) | Role 1 served until its own deadline | Role 2 sends `shutdown` whenever it connected |
| Public game rendezvous (C5) | 600 s per platform, in turn: up to 40 min in a 25-minute job | One 600 s wait for all |
| Android schema 2 loopback (C5) | Fixed 45 s barrier, 90 s limit | The platform's peer timeouts (120 s and 180 s on Android) |
| Role 1's deadline message | "did not connect" also when the match ran out | Names which one; one timer kept (D4, D19) |
| `RUN_CANCELLED` (C6) | Read in steps that never ran on a cancelled run, so it was always `false`, and a cancel failed the gate | The aggregates run on a cancelled run; cancelling by hand waives cancelled macOS jobs (D23) |
| Owner approval (C6) | Any approval the owner ever gave | The owner's latest deciding review, run from the base commit (D18) |
| Wrong binary on an E2E role (C6) | `platform` only echoed the harness | Peers write `build_platform`; the validator compares it |
| Public game environments (C7) | Named after the run's lobby: four new ones per run | `ggpo-e2e-public-game-<platform>` |
| Android SDL2 downloads | Piped into `tar` unchecked; the pin test read one workflow | Checked against the pinned sha256; the test reads every workflow |
| The public game's Android library check | `… && exit 1 \|\| true` hid a `readelf` failure | `readelf` runs on its own |
| Linux lanes | Ran the suite twice (tests on build, then `ctest`) | Once |
| Spectator smoke ports | Fixed; with `SO_REUSEADDR` two runs shared them | Derived from the process id |
| Small fixes | `test_both_matrices_…` checked one matrix; `Repository rules` not required (D20) | Renamed; AGENTS.md says not to merge while it is red |

```mermaid
flowchart LR
    Cancel(["run cancelled<br/>or finished"]) --> Checkout["checkout<br/>(always)"]
    Checkout --> Clean["rendezvous cleanup<br/>(always, never fails)"]
    Clean --> Classifier{"classifier<br/>succeeded?"}
    Classifier -- yes --> Manifest["manifest and<br/>macOS excuses"]
    Classifier -- no --> Fail["gate fails"]
```

Frame Perfect: nothing here ships in the library. The harness changes match
the shape of Frame Perfect's own E2E harness, which can take the same fixes.

### M4: Terraform placement

Findings D1–D3 are the second audit's infrastructure findings (not the
Decisions-table IDs); the comments that said the server was deployed by hand
were fixed in M0.

| Case | Before | Since 1.1.0 |
| --- | --- | --- |
| A server placed by the fallback (finding D1) | The next plan, with the default A1 shape and first availability domain, replaced it; every `master` apply destroyed it before trying A1 again | Shape, size, availability domain and Ubuntu image are chosen when the VM is created and ignored afterwards (decision D3) |
| A newer Ubuntu image (finding D2) | Replaced the server on the next plan | Ignored until the server is replaced for another reason |
| Moving a running server back to A1 | Happened by itself, through a replacement | **destroy**, then **apply**, documented in the Terraform README |
| A refused DuckDNS token (finding D3) | DuckDNS answers `KO` with HTTP 200; `curl -f` succeeded, so the unit looked healthy | An update script fails unless the answer is `OK`, and logs the answer |
| The public game's server (finding D3) | `<subdomain>.duckdns.org:7100`, fixed in the workflow | The deploy's `server_address` output, which carries the lobby port |
| Destroy (finding D3) | Passed an all-zero `container_image` digest | Uses the pinned default |
| The deploy summary | Lobby port only | Also the relay range, from the Terraform output |
| `relay_port_range` | An inverted range had no test | `rejects_an_inverted_relay_range` |

```mermaid
flowchart LR
    Plan["plan on master"] --> Exists{"server<br/>exists?"}
    Exists -- no --> Pick["A1, then the AMD<br/>micro fallback,<br/>every domain"]
    Exists -- yes --> Keep["keep shape, domain<br/>and image"]
    Keep --> Other{"pin or cloud-init<br/>changed?"}
    Other -- yes --> Replace["replace with the<br/>current defaults"]
    Other -- no --> Noop["no change"]
```

Frame Perfect: none. It runs its own matchmaking deployment; the same
`ignore_changes` suits an always-free server that may land on the fallback.

### M5: Vector War and matchmaking

E1 and E2 are the second audit's sample findings; the rest are the third
audit's sample and server items (S1–S14, numbered as in its report).

| Case | Before | Since 1.1.0 |
| --- | --- | --- |
| "Server full" or "rate limited" (E1) | Ignored; 120 s, then "timed out waiting for other players" | Full stops at once with its own message; rate limited re-sends every second and says so on timeout (D28) |
| Win32 player count (E2) | Any count; 5 or more wrote past the four ships | 1 to 4, and up to 32 spectators, shared with SDL (`VwValidSessionCounts`) |
| SDL spectators (E2) | Any number into a 36-entry array | Up to 32, checked before any window |
| Headless ports (E2) | Above 65535 wrapped around | Rejected |
| Headless ready file | Rewritten every millisecond; the first failed write exited 1 silently (the Windows flake on #73, #81) | Written on change, retried; 2 s of failures end the run with a message |
| Lobby cost per datagram (S1) | A full expiry scan on every datagram; buckets for any source, unknown tokens included | One sweep a second; buckets only for live sessions; at most 65,536 sources (D27) |
| A cancelled or crashed player (S2) | Matched for up to 10 s | `LEAVE` on cancel, timeout and failure; 2 s expiry, checked when matching (D26) |
| Players behind one IP (S4) | 5 could wait; the rest timed out | Per client and per IP buckets: about 100 (D27) |
| Start screen after `MATCH` (S9) | No events for up to 13 s; Cancel ignored | Pumped and cancellable at every step |
| Version errors (S10) | Sent without a rate limit | Rate limited |
| Windows round-trip times (S11) | `GetTickCount`, 10-16 ms steps | The performance counter |
| GGPO's local port (S12) | Probed on loopback only | Probed on every interface, as GGPO binds it; the remaining race is a known limit (D30) |
| `MATCH` size (S14) | Not checked against the group size | Refused |
| Docs and trios (S3, S5–S7, S13) | Wrong loopback-test platforms, backoff gaps and reply rule; stale internet_play rows and boxes; open CI tasks without links | Corrected; the CI tasks link `master` runs, macOS still open |
| `master`'s Infrastructure gate (S8) | Red when macOS gets no runner | Unchanged, the owner's choice (#71 closed; D29) |

```mermaid
flowchart LR
    Join["JOIN every 500 ms<br/>(1 s while rate limited)"] --> Lobby{"lobby"}
    Lobby -- WAITING --> Join
    Lobby -- "ERROR full" --> Stop["stop, LEAVE"]
    Lobby -- MATCH --> Size{"group<br/>size?"}
    Size -- wrong --> Stop
    Size -- right --> Bind["BIND, then PEERS<br/>(Cancel works)"]
    Cancel(["Cancel or<br/>timeout"]) --> Stop
    Silent(["client gone"]) --> Expire["dropped after 2 s"]
```

Frame Perfect: nothing here ships in the library, and Frame Perfect runs its
own server. Its client and server can take the same lessons: a `LEAVE` and a
short expiry, per-client rate limits, expiry on a timer, and a performance
counter for round-trip times (its sources also use `GetTickCount`).

### M7: library, fourth audit

Numbered as in the fourth audit's library review (L1–L6). L5 is advice for
Frame Perfect (below); L6, the changed `status` assertion, is D9.

| Case | Before | After |
| --- | --- | --- |
| Raising the delay to 50–60 (L1) | 1.1.0 allows 60, but the unacknowledged history held 64 frames: the padding plus the round trip filled it, the sender dropped the peer and the two played on apart | The history holds 128 frames (D31); a raise to `GGPO_MAX_FRAME_DELAY` plays on with equal checksums. `GGPO_MAX_FRAME_DELAY` stays 60 |
| A goodbye while synchronizing (L2) | Dropped with the input; a synchronizing endpoint has no timeout, so it never ended | Ends the endpoint once, as in `Running` |
| `ggpo_set_frame_delay` on a slot not added (L3) | Accepted (only remote endpoints were refused); that delay then held `ggpo_set_max_frame_delay` above it | `INVALID_PLAYER_HANDLE`: only players added as local take a delay, and only they count for the maximum |
| A second, lower disconnect report (L4) | `PollNPlayers` re-simulates and sent `DISCONNECTED_FROM_PEER` again for the same player (3–4 player games) | Re-simulates from the lower frame; one event per player (D32) |

```mermaid
flowchart LR
    Raise["delay 0 → 60"] --> Pad["60 padding<br/>frames queued"]
    Pad --> RTT["+ frames sent<br/>before the first ACK"]
    RTT --> Fit{"history<br/>128?"}
    Fit -- "yes (now)" --> Play["plays on,<br/>equal checksums"]
    Fit -- "64 (before)" --> Drop["peer dropped,<br/>sides diverge"]
```

Frame Perfect: it keeps the delay from 0 to 4 and sets it on the local
handles `ggpo_add_player` returned, so L1 and L3 change nothing for it; the
history grows by 64 inputs per endpoint and the wire format is unchanged. L2
and L4 help its 3–4 player games and its goodbye-on-close patch: a peer that
leaves as the handshake ends is reported, and each departure once. L5: its
first `ggpo_set_frame_delay` should stay checked against the error code, as
1.1.0 refuses values above the session maximum.

### M8: build and CI, fourth audit

Numbered as in the fourth audit's build and CI review (B1–B10). B1, a release
dry run before the tag, and B6, the versioned names, belong to the release
pull request.

| Case | Before | After |
| --- | --- | --- |
| Owner approval (B2) | A required `Fork owner approval` check from `owner-approval.yml`. A pull request runs its own copy of that workflow, so it could change the check or add a passing job of the same name; the docs said an approval survived pushes, but the ruleset dismissed it | A second ruleset, `Owner approval`: one approving review, dismissed on push, the owner as bypass actor; the workflow, its script and tests are removed (D33, D34) |
| The cancel annotation (B3) | Searched anywhere in an annotation | The whole annotation must be GitHub's message |
| macOS job time limits (B3) | Six macOS jobs on GitHub's 360-minute default | 60 minutes, as the network diagnostics build; a rule test covers every macOS job |
| A flavor passed with a changed `BUILD_SHARED_LIBS` (B4) | The CMake comment said it won; the reset overrode it | Comment and guides say the reset wins; `shared-libs` checks it (D35) |
| The DEB's `libc6` minimum (B5) | Only its presence was checked | Compared with the newest `GLIBC_` the library uses and the release ceiling |
| `/MT` embedding (B7) | Only a `/MT` consumer of an installed SDK was tested | `cmake_embed-mt_contract` on MSVC: a `/MT` parent embeds static GGPO and links |
| macOS Intel test runners (found by #89's CI) | Since #84, `tests/CMakeLists.txt` replaced the workflow's bare `python3` with the arm64 build machine's Homebrew path, so 35 of 71 tests were "Not Run" on Intel runners | A `PYTHON_EXECUTABLE` passed in wins; `cmake_python_contract` checks it |
| Infrastructure PR paths (B9) | Without the public game's harness | Unchanged: PR runs do not play the game, and the platform builds' CTest tests the harness |
| `VW_MATCHMAKING_HOST` port (B10) | Assumes 7100 | Left to M9 with the samples |

```mermaid
flowchart LR
    PR(["outside PR"]) --> Checks["checks ruleset<br/>(no bypass)"]
    PR --> Approval["Owner approval ruleset<br/>1 review, dismissed on push"]
    Own(["owner's PR"]) --> Checks
    Own --> Bypass["bypass at merge<br/>(this ruleset only)"]
```

Frame Perfect: nothing here changes the library. `embed-mt` covers its FBNeo
`/MT` build. B8: when GGPO is embedded with both flavors, `GGPO::GGPO` is the
shared library; the port should set `BUILD_SHARED_LIBS` to `OFF` before
`add_subdirectory`, or link `GGPO::static`, to link GGPO in statically.

### M9: samples and server, fourth audit

Numbered as in the fourth audit's samples and server review (S1–S9), plus
B10 from the build and CI review.

| Case | Before | After |
| --- | --- | --- |
| A rate-limited `JOIN` (S1) | Did not refresh the player, who re-sends once a second while limited, so it could expire while still sending | Counts as seen |
| A spoofed flood (S2) | Undocumented | Matchmaking says what players see (rate limited, or no answer once 65,536 forged sources fill the table); a return-routability cookie is planned after 1.1.0 (D38) |
| A `JOIN` while the server is full (S3) | Left an empty group behind for each new lobby code | No group until a member joins |
| Win32 spectating (S4) | Asked for `NUM_PLAYERS` arguments, so 3 or 4 players could not be spectated | One shared parser: the word and the host |
| No relay ports free (S5) | "Server full" to every member, which ends matchmaking on 1.1.0 clients | `ERROR_RELAY_BUSY` (4) to the sender only; the group waits and retries; the client keeps waiting and says so on timeout (D37) |
| A `JOIN` reordered after its `LEAVE` (S6) | Queued the player again | Ignored for 2 s; remembered only for a real withdrawal |
| The headless ready file (S7) | A failed removal was not retried; a failure streak survived the paths unsettling | `vw_ready_file.h`: both retried, each streak on its own 2 s budget |
| GUI ports and `spectate` (S8) | Ports above 65535 wrapped; Win32 matched `spectate` case-sensitively | 1 to 65535; any case (`VwParsePort`, `VwIsSpectate`) |
| Docs and counts (S9) | internet_play lacked `LEAVE` and said "per source"; `WAITING` counted stale members between sweeps | Corrected; `WAITING` counts members seen within 2 s; a new LEAVE-vector check |
| The public host's port (B10) | Releases pass the host alone, so clients rely on 7100 | `test_matchmaking_port` keeps the client, server and Terraform defaults equal |

```mermaid
flowchart LR
    Full["group full"] --> Ports{"relay<br/>ports?"}
    Ports -- yes --> Match["MATCH to all"]
    Ports -- "no (now)" --> Busy["RELAY_BUSY to the sender;<br/>group waits, next JOIN retries"]
    Ports -- "no (before)" --> AllFull["SERVER_FULL to all;<br/>1.1.0 clients stop"]
```

Frame Perfect: nothing here ships in the library. Its own server and client
can take the same lessons: "relay busy" apart from "server full", a guard
against a `JOIN` that overtakes its `LEAVE`, and a limited request still
counting as alive.

### M10: fifth audit

Numbered as in the fifth audit's reviews: library L1–L5, build B1–B3, CI
C1–C3, samples and server S1–S3. One draft off `master` (owner, D40).

| Case | Before | After |
| --- | --- | --- |
| A disconnect after an earlier misprediction (L1) | A peer's last inputs, handled in the same poll as its goodbye, marked frame F wrong; the disconnect re-simulated from the peer's later last frame, and `InputQueue` failed an assertion | The re-simulation starts at the earlier of the two (D39); `disconnect-rollback` replays the peer's real inputs |
| A goodbye while synchronizing (L2) | The fourth pass's fix accepted it only with magic 0: a synchronizing endpoint expects the remote magic it learns at the end of the handshake, and real magic is never 0 | Also accepted with the magic of a `SyncReply` that answered this endpoint's own request (D43) |
| Local input for a remote handle (L3) | `GGPO_OK`, then an assertion when that peer's input for the frame arrived | `INVALID_PLAYER_HANDLE` |
| Spectator input past a peer's last input (L4) | Disconnecting the local player set each peer's last frame to the current frame; spectators got uninitialized bytes for the frames between | Zeros (D44) |
| Time sync with unequal frame delays (L5) | The remote frame estimate includes the peer's delay | Documented in Networking and API; fixed after 1.1.0 (D41) |
| Embedded output directories (B1) | GGPO's Debug and Release output directories replaced the parent's; a parent's program did not find a shared `GGPO.dll` | Set only when GGPO is the top-level project; the static PDB keeps its own path (D45); `cmake_embed-output_contract` |
| The Android consumer command (B2) | `CMAKE_PREFIX_PATH`, which the NDK toolchain re-roots | `GGPO_DIR`, as the guide's prose says |
| The RPM's libraries (B3) | The guides said `/usr/lib` | `/usr/lib64` for the RPM |
| E2E on stacked and retargeted pull requests (C1) | Only pull requests based on `master` ran it; a stacked one never reported the required check, and a retarget starts nothing | Every pull request; after a retarget, close and reopen (D40); `test_gate_triggers` |
| Waiting runs (C2) | The docs said `master` and manual runs always finish | Not cancelled once started; a waiting run is replaced by a newer one in its group |
| The E2E manifest count (C3) | The docs said 22 reports | 36 (20 generic, 16 Vector War); `test_doc_facts` ties it to the validator |
| A player who leaves after `MATCH` (S1) | The others waited at "Connecting to peers" until they quit; the docs blamed a GGPO timeout that does not apply while synchronizing | The Win32 and SDL frontends give up 15 s after a match without `RUNNING`, with a message (D42) |
| A LAN address two players share (S2) | The path proxy dropped data from it when the first player with that candidate was not validated there | It keeps looking for the validated one |
| The server README and internet_play plan (S3) | Described the client before the path proxy | As built |

```mermaid
flowchart LR
    Inputs["peer's last inputs:<br/>frame F wrong"] --> Bye["its goodbye,<br/>same poll"]
    Bye --> Seek{"re-simulate from"}
    Seek -- "last frame (before)" --> Assert["assertion in<br/>InputQueue"]
    Seek -- "min(F, last frame) (now)" --> Play["plays on with the<br/>peer's real inputs"]
```

Frame Perfect: L1 is the fix it needs most; its 2–4 player games send a
goodbye on close, so a player who quits mid-match hit the assertion on every
other machine whenever the goodbye came with inputs that corrected a
prediction. L2 makes its goodbye-on-close patch work during the handshake.
L3 and L4 do not apply (local handles only, spectators relayed by the app). L5
does not apply with equal delays. B1 does not apply: it embeds static GGPO and
links by target name, with no GGPO output path in its build. Its own
matchmaking client needs a sync deadline like S1's.

### M11: sixth audit

Numbered as in the sixth audit's reviews (C1–C3, L1, B1, S1). One draft off
`master` (owner).

| Case | Before | After |
| --- | --- | --- |
| Stacked pull requests (C1) | Every lane skipped and the seven required aggregates passed; after a retarget those passes still satisfied the ruleset, so the pull request could merge untested (#90's checks were all green) | The classifier reports `stacked`, and each required aggregate fails with "Stacked pull request: nothing was tested" until a reopen or push runs full CI; `AGENTS.md` says to close and reopen after a retarget (D47) |
| Doc slips (C2, C3) | CI Workflows said E2E starts on "PR to `master`"; Testing said `master` runs are never cancelled | Every PR; not cancelled once started, a waiting run replaced |
| Spectator input past a peer's last input (L1) | Pass 5 sent zeros, but the host's game ran those frames on its prediction, the peer's last input, so spectators drifted | The input the game ran with: the last input, or zeros if none (D46) |
| Embedded output directories (B1) | Pass 5 dropped GGPO's own directories whenever embedded; with GGPO's tests or Vector War turned on and no parent directories, a shared `GGPO.dll` was not next to them on Windows | GGPO's directories are kept unless the parent sets any (D48); `cmake_embed-tests_contract` |
| internet_play status (S1) | Listed the done M6-T01 as open | Removed |

```mermaid
flowchart LR
    Stacked(["stacked PR"]) --> Red["required aggregates fail:<br/>nothing tested"]
    Red --> Merge["PR below merges"]
    Merge --> Retarget["retarget to master<br/>(starts nothing)"]
    Retarget --> Reopen["close and reopen<br/>or push"]
    Reopen --> Full(["full CI"])
```

Frame Perfect: none of these reach its use of GGPO. It relays spectators
itself and never disconnects its local player through GGPO (L1); it embeds
static GGPO without GGPO's tests or Vector War (B1); C1 is this repository's
CI.

### M12: review of #93

One read-only review of #93's changes (merge `4c96f62`) instead of another
repository-wide pass (owner). It found one defect and one wording point.

| Case | Before | After |
| --- | --- | --- |
| A parent's other configurations (F-1) | D48 kept GGPO's directories for Debug and Release only; a parent's RelWithDebInfo or MinSizeRel still put `GGPO.dll` and GGPO's tests in different directories, though the guides promised one | The configuration-free `CMAKE_*_OUTPUT_DIRECTORY` follow the same layout with `$<CONFIG>` (D49); `embed-tests` also checks RelWithDebInfo |
| Re-running a labelled stacked pull request | CI Workflows said "Re-run"; since D47, **Re-run failed jobs** keeps the stacked result and stays red | **Re-run all jobs** |

Frame Perfect: none; it embeds static GGPO without GGPO's tests, and the
settings are scoped to GGPO's directories.

## Frame Perfect compatibility

Frame Perfect calls GGPO from
[`ggpo_bridge.cpp`](https://github.com/Frame-Perfect-BR/frame-perfect-rollback-netcode/blob/main/rollback_netcode/core/ggpo_bridge.cpp)
against a vendored copy with nine local patches (goodbye on close, chat, Linux,
skipped frames when the delay rises, among others).

| Finding | Frame Perfect today | Effect of the fix |
| --- | --- | --- |
| `num_players` 1–4 | 2–4 players | None |
| SyncTest `frames` 1–9 | Distance from a command-line option, no upper bound | 10+ already fails in its vendored copy; becomes an error code. Frame Perfect's option should be bounded |
| `ggpo_add_local_input` size | Always the session size | None |
| 18-byte combined input (#74) | Up to 4 × 8 bytes, plus 4 check bytes in P2P | P2P keeps inputs per player: none. A 4 × 8 SyncTest overflows its vendored copy; now rejected |
| Silent spectator stops the host | Relays spectators itself | None today; needed before native spectators |
| `save_game_state` / `load_game_state` results | Return `false` on errors | Documented as ignored (D2); no behavior change |
| `ggpo_set_frame_delay` range | Changes the delay at run time | The cap must allow its values |
| `DllMain` in the static library | Links GGPO into its own binaries | Removing it avoids a `DllMain` clash |
| Packet validation, spectator timeout and goodbye, clock wrap | Two to four players over P2P; spectators relayed by the app | Valid traffic is unchanged; the wire format is unchanged, so its vendored peers interoperate |
| `ggpo_synchronize_input` buffer checks | Passes players × (input + 4 check bytes) | None |
| `ggpo_set_frame_delay` negative | Clamps 0–4 | None |
| Connect status merge (F1) | 3–4 player games, where a peer may disconnect a player | Fixes #81's dropped input; after a disconnect it keeps the peer's lowered frame, where the vendored copy keeps the higher one |
| First frame 0–60, input size, input before sync (F2–F4) | Delay 0–4; the same input size on every peer | Its traffic passes every check |
| Maximum frame delay (F8) | Delay 0–4, set on local players | Under the default 30; no call needed. Peers need not agree on the maximum |
| Event-queue and packet limits (F5, F6) | Up to 4 × 8 bytes of input, plus 4 check bytes | Long catch-ups and noisy input span packets instead of failing an assertion |
| 32 spectators (F7) | Relays spectators itself | None today; native spectators get the full count |
| Embedding (G1) | Its tests `add_subdirectory` GGPO and link `GGPO` | With `FP_NETCODE_GGPO=ggpo-next` it links `GGPO::GGPO`; its build type, configuration types and CTest stay its own, and GGPO's tests no longer run in its build |
| MSVC runtime (G2), `/GL` (G6) | FBNeo builds `/MT` | A source build with `CMAKE_MSVC_RUNTIME_LIBRARY=MultiThreaded` links; inside its own build the parent's runtime setting applies |
| Hidden exports (G9) | Calls only `ggpo_*` | None |
| PIC (G5) | Links executables | None; a libretro core could link `libGGPO.a` |
| 128-frame history (L1) | Delay 0–4 | None; 64 more inputs per endpoint, same wire format |
| Goodbye while synchronizing (L2) | Vendored goodbye-on-close patch | A peer that closes as the handshake ends is reported instead of hanging |
| Delay only for local players (L3) | Sets it on its local handles | None |
| One disconnect event per player (L4) | Handles `DISCONNECTED_FROM_PEER` in 3–4 player games | No second event for the same player |
| Embedded flavor (B8) | Embeds GGPO with `add_subdirectory` | Set `BUILD_SHARED_LIBS` to `OFF` first, or link `GGPO::static`; `GGPO::GGPO` is shared when both flavors build |
| `/MT` embedding (B7) | FBNeo builds `/MT` | Now tested on MSVC |
| Disconnect after a misprediction (M10 L1) | Goodbye on close, 2–4 players | The players who stay no longer stop on an assertion when someone quits |
| Goodbye with the real magic (M10 L2) | Vendored goodbye-on-close patch | A peer that closes during the handshake is reported |
| Local input handle, spectator zeros (M10 L3, L4) | Local handles; app-relayed spectators | None |
| Time-sync bias (M10 L5) | The same delay on every peer | None; a later fix changes `TIMESYNC` only with unequal delays |
| Embedded output directories (M10 B1) | Links `GGPO::GGPO` by target, static | None |
| Matchmade sync deadline (M10 S1) | Its own client and server | Lesson: give up when a matched peer never synchronizes |
| Spectator input as played (M11 L1) | App-relayed spectators | None |
| GGPO's output directories when the parent sets none (M11 B1) | Embeds static GGPO, links by target | None; its static library goes back to GGPO's `lib/<arch>/<Config>` |

## Tests

| Milestone | Tests |
| --- | --- |
| M0 | Anchor check through the GitHub markdown API; `.github/ci/tests` |
| M1 | New contract cases for every rejected argument and packet, each failing before its fix |
| M2 | `cmake_<section>_contract` (`embed`, `shared-libs`, `sdk-off`, `check-deps`); a shared-library consumer (`plugin.c`); the Linux audit's export and architecture checks; the DEB's `libc6` check; a Fedora RPM install; a `/MT` consumer on MSVC; each failing on `master` |
| M6 | New `robustness_contract` sections (`status`, `first-frame`, `size`, `syncing`, `flood`, `sender`) and `public_api_contract` sections (`frame-delay`, `spectators`, `synctest-null`), each failing on `master` |
| M2 | Packaging and build-order checks |
| M3 | New `.github/ci/tests` files (`test_rendezvous_cleanup_steps`, `test_owner_approval`, `test_peer_timeouts`, `test_run_cancelled_flag`, `test_ci_checks_fail`) and cases in `test_affected_areas`, `test_infrastructure_paths`, `test_sdl2_pin`; new `tests/e2e` cases for the cleanup, the pair release, the shared public-game wait and its environments, and `build_platform`; each failing on `master` |
| M4 | `terraform test`: `placement_kept` (a fallback VM keeps its placement and image), `placement_new_vm` and `placement_wrap` (the host runs that place a new VM, moved to files of their own, D25), `rejects_an_inverted_relay_range`, and the DuckDNS script assertions (D24); new `.github/ci/tests/test_matchmaking_deploy.py` runs the update script with a fake `curl` and checks the deploy workflow; each failing on `master` except the inverted range, which is coverage only |
| M7 | `robustness_contract` sections `goodbye-syncing` and `disconnect-once`; `public_api_contract` section `delay-handle`; embedder contract `max-delay-raise` (app peer build, new `GGPO_SMOKE_MAX_DELAY`); each failing on `master` |
| M8 | `.github/ci/tests`: `test_macos_timeouts` (new), `test_deb_glibc` (new), `test_only_githubs_whole_message_waives` in `test_runner_availability`; `cmake_shared-libs_contract` (two new checks, coverage of the doc fix) `cmake_embed-mt_contract` (MSVC, coverage) and `cmake_python_contract`; the rule tests and `python` fail on `master` |
| M9 | Server: `FourthAudit` (5 cases, each failing on `master`) and two changed expectations (D36); client: relay busy in `net_proxy_tool --client-errors` (fails with `master`'s client); `CheckCommandLine` in `vectorwar_start_form_contract` and the new `vectorwar_ready_file_contract` (new helpers; the old parsing and loop are in the diff); `vectorwar_net_contract`'s LEAVE-vector check; `test_matchmaking_port` (coverage) |
| M10 | `robustness_contract` sections `goodbye-magic`, `disconnect-rollback`, `local-input-handle`, `spectator-gap`; `cmake_embed-output_contract`; `.github/ci/tests`: `test_doc_facts`, `test_gate_triggers`; `CheckSyncDeadline` in `vectorwar_start_form_contract`; the new `vectorwar_path_proxy_contract`; each failing on `master` (`CheckSyncDeadline` does not build there: the helper is new) |
| M11 | `test_gate_triggers` `StackedGates` (2 cases); `cmake_embed-tests_contract`; `spectator-gap` changed to expect the last input and gaining a player who sent nothing and a check against the input the host's game ran with (D46); each failing on `master` |
| M12 | `cmake_embed-tests_contract` also checks RelWithDebInfo (a second configure on single-config generators, a third configuration type on multi-config ones); fails on `master` with both Unix Makefiles and Ninja Multi-Config |
| M5 | Server: `Leaving`, `SharedAddress` and `FloodCost` cases and a `LEAVE` codec case (12 of 13 fail on `master`; the nonce check is coverage); client: `net_proxy_tool --client-errors` against a scripted lobby (5 cases fail on `master`), the clock check (fails only with `GetTickCount`, so on Windows), `TestLeave` in `vectorwar_net_contract`; frontends: `CheckSessionCounts` in `vectorwar_start_form_contract`; headless: ports and the ready file in `vectorwar_headless_negative_contracts` (both fail on `master`) |

## Decisions

| ID | Decision | Why |
| --- | --- | --- |
| D1 | Every fix is checked against the Frame Perfect port (owner, golden rule) | The port is the next milestone after 1.1.0 |
| D2 | `save_game_state` / `load_game_state` results stay ignored and are documented; SyncTest only guards a null save (owner) | No behavior change for embedders, Frame Perfect included |
| D3 | `ignore_changes` on the server's availability domain, shape and image (owner) | A running server keeps its placement; a pin or cloud-init change still replaces it |
| D4 | Leave role 1's 20 minutes in the main E2E matrix (owner) | Partners outside macOS have not arrived that late |
| D5 | One stacked draft per area (owner) | Each area reviewable on its own |
| D6 | `.github/release-notes.md` keeps no table of contents; it is the release body (owner, 2026-12-23) | GitHub shows it as the release text, where a ToC is noise; the rule for docs does not cover it |
| D7 | The frame delay bound is per session: `ggpo_set_max_frame_delay`, 0 to `GGPO_MAX_FRAME_DELAY` (60), default `GGPO_DEFAULT_MAX_FRAME_DELAY` (30) (owner) | Games pick their own limit; 60 frames is a second at 60 Hz, far above any playable delay |
| D8 | A receiver checks a peer's first frame against the fixed 60, not its own session's maximum | Peers with different maximums still play together |
| D9 | The #81 connect-status assertions that expected a dropped packet now expect the packet's input to be used | They tested the behavior F1 removes; the scenario and the "status changed nothing" check stay |
| D10 | A peer's disconnect older than the rollback window stays a known limit | Fixing it needs a design for rolling back past the window; documented in Networking |
| D11 | B1 dropped: Linux packages keep `project()`'s version on a prerelease tag (owner) | No prerelease tag has been used; documented in Build |
| D12 | MinGW zips flat, like MSVC (owner) | Matches the guide; one upgrade row for the old folder |
| D13 | `GGPO_BUILD_SDK=OFF` builds Vector War against an installed SDK (owner) | A clear meaning for the option instead of an error |
| D14 | Embedded: library only, `GGPO::GGPO`, no plain `GGPO` alias (owner) | Frame Perfect's ggpo-next option links the namespaced target |
| D15 | The RPM is packed from a second install with `lib64`; DEB, tarball and source installs keep `lib` (owner) | Fedora-correct without changing anyone else's layout |
| D16 | Drop `/GL` and `/GS-`; document separate Debug and Release prefixes, no `d` postfix (owner) | A static library for any VS 2022+ toolset, stack cookies on, no renamed files |
| D17 | Hidden visibility on ELF and Mach-O (owner) | Only the API is exported, as on Windows; a game's `Log()` no longer clashes |
| D18 | Owner approval counts the owner's latest deciding review; pushes keep it (owner). Superseded by D33: the ruleset already dismissed approvals on push | "Active" approval, without a re-approval for every push |
| D19 | Role 1 keeps one timer for the wait and the match; only its message changes (owner) | D4 stands |
| D20 | `Repository rules` stays optional (owner) | AGENTS.md says not to merge while it is red |
| D21 | The changed expectation in `test_server_and_infrastructure` (matchmaking server areas) | It asserted the routing this fix changes; a new test covers each platform. Flagged as an exception to "add, never replace" |
| D22 | The native E2E gate stays skipped on pull requests the owner did not start; documented in Testing (owner) | Only the owner can start the secret-using jobs today; running them for approved fork pull requests (`workflow_run`, posting the gate to the head commit) is deferred |
| D23 | The owner cancelling a run by hand waives its cancelled macOS jobs, read from GitHub's "canceled by" annotation; every other job must still pass (owner) | Stops waiting on macOS runners without a re-run; GitHub cancels whole runs only, so an E2E cancel must wait for the other pairs |
| D24 | The DuckDNS test's `ExecStart` assertion changed from the `curl` line to the update script, with new assertions for the script | It asserted the command this fix replaces; the URL, the root-only token and the timer assertions stay. Flagged as an exception to "add, never replace" |
| D26 | `LEAVE` (type 10, version 2, 20 bytes, never answered) and a 2 s waiting expiry (owner) | Additive: an older server drops the type, older clients re-send every 500 ms |
| D27 | Rate limits per client (10/s) and per IP (200/s); buckets only after the token check; at most 65,536 sources, new ones dropped while full (owner) | Carrier-grade NAT players queue together; a flood cannot grow the table or the per-datagram cost |
| D28 | "Server full" ends matchmaking at once; "rate limited" keeps waiting, re-sending every second (owner) | A clear message instead of a 120 s timeout |
| D29 | `master`'s Complete infrastructure checks stays red when macOS gets no runner (owner) | #71's excuse was closed as too hacky; the check is not in the ruleset |
| D30 | GGPO's failed bind stays an `ASSERT`; documented as a limit | A library change; open: owner to decide whether it becomes an error code |
| D31 | The unacknowledged history grows from 64 to 128 frames; `GGPO_MAX_FRAME_DELAY` stays 60 (owner) | Keeps the API's documented range; 60 padding frames plus the frames sent before the first acknowledgement fit with room |
| D32 | `DISCONNECTED_FROM_PEER` is sent once per player; a later, lower report only re-simulates | The event means "this player left", which happens once; documented in the header and API |
| D33 | Approval is a ruleset: `Owner approval` requires one approving review, dismissed on push, with the owner (admin role) as its only bypass actor; the checks ruleset keeps no bypass (owner) | A check a pull request can run its own copy of cannot gate it; GitHub's own review rule can |
| D34 | `owner-approval.yml`, `owner_approval.py` and `test_owner_approval.py` are removed; `affected_areas.py` keeps the workflow's entry | The code they tested is gone. Flagged as an exception to "add, never replace"; the entry keeps `test_affected_areas`' assertion |
| D35 | A changed `BUILD_SHARED_LIBS` keeps overriding a `GGPO_BUILD_*` passed in the same configure; the comment and guides now say so | CMake cannot tell a value passed now from a cached one, so "the explicit one wins" would misfire when the same value is passed again |
| D36 | Two server test expectations changed: `test_no_relay_ports_…` now expects relay busy to the sender, and `test_leave_after_match_…` expects a `JOIN` with the left nonce to be ignored; each keeps its intent and gains a new check | They asserted the behavior S5 and S6 remove. Flagged as an exception to "add, never replace" |
| D37 | `ERROR_RELAY_BUSY` (4), additive: older clients ignore an unknown code and keep waiting | The server had no way to say "try again" for a full relay pool without ending matchmaking |
| D38 | A spoofed flood is documented, not fixed; the return-routability cookie is a protocol change after 1.1.0 (owner) | Forged sources can always empty a bucket; only a cookie stops it |
| D39 | A disconnect re-simulates from the earlier of the player's last frame and the first frame an input queue found mispredicted | Input handled in the same poll can mark an earlier frame wrong; starting later fails `InputQueue`'s assertion, and `CheckSimulation` would seek to that frame anyway |
| D40 | Pass 5 lands as one draft off `master`. Retargeted pull requests get full CI by a close and reopen (or a push), not by an `edited` trigger or a dispatch workflow; E2E drops its `master`-only filter (owner) | `edited` cannot be limited to base changes: a title edit would cancel running CI and report skipped, passing required checks. One draft leaves no stack to retarget |
| D41 | The time-sync bias from unequal frame delays (L5) is documented, and fixed after 1.1.0 (owner) | The fix changes `TIMESYNC` against 1.0.0 peers; with equal delays nothing changes |
| D42 | The 15 s sync deadline applies to matchmade sessions in the Win32 and SDL frontends; direct play keeps waiting (owner chose the deadline; its scope follows S1) | Matched players start together, so 15 s without `RUNNING` means one left; in direct play the second player may start minutes later. 15 s is the headless runner's limit |
| D43 | While synchronizing, a goodbye is accepted with the magic of a `SyncReply` that echoed this endpoint's random value; `_remote_magic_number` is still set only when the handshake completes | The echo proves the sender answered this endpoint; leaving the remote magic alone keeps 1.0.0's handling of sync requests and other messages |
| D44 | Spectators get zeros for frames past a peer's last input when the local player disconnects (superseded by D46) | The bytes were uninitialized; sending the players' disconnect state is a wire change (out of scope) |
| D45 | GGPO sets its per-configuration output directories only as the top-level project; the MSVC static PDB keeps GGPO's own library directory (narrowed by D48) | The parent's output directories decide where its programs find a shared GGPO; the PDB's install rule reads that fixed path |
| D46 | Spectators get the input the game ran with for frames past a peer's last input: that input, or zeros if the peer sent none. The pass-5 `spectator-gap` assertion that expected zeros now expects the last input (owner OK), and new checks compare with the queue's prediction | Zeros differed from what the host played, so native spectators drifted. Flagged as an exception to "add, never replace": the old assertion encoded the bug |
| D47 | A stacked pull request's seven required aggregates fail; full CI after a retarget still needs a close and reopen or a push (D40) (owner) | A passing result from a run that tested nothing must not count after a retarget; failing blocks nothing while stacked, since the rulesets cover `master` only |
| D48 | Embedded, GGPO keeps its own output directories unless the parent sets any `CMAKE_*_OUTPUT_DIRECTORY` | A parent with directories gets its own (D45); without them, GGPO's tests and Vector War must find a shared `GGPO.dll` next to them on Windows |
| D49 | GGPO also sets the configuration-free `CMAKE_*_OUTPUT_DIRECTORY` to its layout with `$<CONFIG>`, under D48's condition | Covers a parent's other configurations; the per-configuration settings still decide Debug and Release, so GGPO's own builds and the release artifact paths are unchanged |
| D25 | Three host runs that place a new VM moved, unchanged, to `placement_new_vm.tftest.hcl` and `placement_wrap.tftest.hcl` | With `ignore_changes`, a run after an apply in the same file keeps the earlier placement; Terraform 1.9 has no per-run state key |
