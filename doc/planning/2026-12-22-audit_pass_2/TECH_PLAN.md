# TECH_PLAN — Second repository audit before 1.1.0

Status: In review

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
| 3 | M2 | Build and release (B1–B6) |
| 4 | M3 | CI and the E2E harness (C1–C3, C5–C7) |
| 5 | M4 | Terraform placement (D1–D3) |
| 6 | M5 | Vector War and the matchmaking client (E1–E2) |

```mermaid
flowchart LR
    Audit["4 reviews,<br/>63 findings"] --> M0["PR 1: planning<br/>and docs"]
    M0 --> M1["PR 2: library"]
    M1 --> M2["PR 3: build<br/>and release"]
    M2 --> M3["PR 4: CI<br/>and E2E"]
    M3 --> M4["PR 5: infra"]
    M4 --> M5["PR 6: samples"]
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

## Tests

| Milestone | Tests |
| --- | --- |
| M0 | Anchor check through the GitHub markdown API; `.github/ci/tests` |
| M1 | New contract cases for every rejected argument and packet, each failing before its fix |
| M2 | Packaging and build-order checks |
| M3 | New cases in `.github/ci/tests` and `tests/e2e` |
| M4 | `terraform test` cases for the lifecycle rule |
| M5 | Vector War contract cases |

## Decisions

| ID | Decision | Why |
| --- | --- | --- |
| D1 | Every fix is checked against the Frame Perfect port (owner, golden rule) | The port is the next milestone after 1.1.0 |
| D2 | `save_game_state` / `load_game_state` results stay ignored and are documented; SyncTest only guards a null save (owner) | No behavior change for embedders, Frame Perfect included |
| D3 | `ignore_changes` on the server's availability domain, shape and image (owner) | A running server keeps its placement; a pin or cloud-init change still replaces it |
| D4 | Leave role 1's 20 minutes in the main E2E matrix (owner) | Partners outside macOS have not arrived that late |
| D5 | One stacked draft per area (owner) | Each area reviewable on its own |
| D6 | `.github/release-notes.md` keeps no table of contents; it is the release body | Open: owner to confirm |
