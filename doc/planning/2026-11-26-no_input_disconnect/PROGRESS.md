# PROGRESS — Disconnect before any input

Status: Merged (#43, 2026-12-22). M0 and M1 done, CI green; open: M2-T01, M2-T02

[Product brief](PRD.md) · [Technical plan](TECH_PLAN.md)

## Contents

- [Milestones](#milestones)
  - [M0: Reproduce](#m0-reproduce)
  - [M1: Fix (depends: M0)](#m1-fix-depends-m0)
  - [M2: Release (depends: M1)](#m2-release-depends-m1)
- [Evidence ledger](#evidence-ledger)
- [CI runs](#ci-runs)

## Milestones

```mermaid
flowchart LR
    M0["M0: reproduce<br/>(done)"] --> M1["M1: fix<br/>(done, CI pending)"]
    M1 --> M2["M2: release<br/>with 1.1.0"]
```

### M0: Reproduce

- [x] M0-T01: Peer contract: player 1 leaves after the handshake, before its
  first input; player 2 must see the disconnect and continue. Fails on
  `master` with the `FindSavedFrameIndex` assert: `no-input-disconnect`,
  cases `timeout` and `goodbye`, registered as `master-failure` in the
  reproduction commit.
- [x] M0-T02: The same through `ggpo_disconnect_player` before any input:
  the `disconnect-player` case. The three-player variant is its own change
  ([D2](PRD.md#decisions), decided 2026-12-21).
- [x] M0-T03: `Sync` unit case for a rollback to frame 0 after a start on
  prediction alone (`sync_contract`).

### M1: Fix (depends: M0)

- [x] M1-T01: D1 decided 2026-12-21: clamp the rollback target in
  `DisconnectPlayerQueue`.
- [x] M1-T02: Implemented; the contract switched to `pass`; existing tests
  unchanged. Docs: [Synchronization.md](../../architecture/Synchronization.md#disconnecting-a-player),
  [Testing.md](../../architecture/Testing.md#embedder-contracts).
- [x] M1-T03: All native CI lanes green; the weekly sanitizer workflow on the
  branch. Both green on `c113684`, after the rebase onto #69 (see
  [CI runs](#ci-runs)).

### M2: Release (depends: M1)

- [ ] M2-T01: A row in the Developer Guide's "Upgrading from 1.0.0" (English
  and Japanese), which #52 adds, and in the 1.1.0 release notes
  ([embedder support](../2026-12-14-embedder_support/PROGRESS.md) M6-T03).
  The Developer Guide rows and a README bullet (English and Japanese) are in
  #52; the release notes remain.
- [ ] M2-T02: Frame Perfect: drop `--known-crash` from
  `session_no_input_disconnect` when its migration reaches 1.1.0.

## Evidence ledger

| Task | Commit / artifact | Command / method | Environment / input | Result |
| --- | --- | --- | --- | --- |
| M1-T02 | #43 branch | `ctest` (full) | Linux, GCC 16, Release | 56 of 56 pass |
| M1-T02 | #43 branch | `sync_contract`, `linux_embedder_no-input-disconnect` under ASan + UBSan, CI's `ASAN_OPTIONS` and `UBSAN_OPTIONS` (`halt_on_error=1`) | Linux, Clang 23, static | 2 of 2 pass, no sanitizer finding |
| M1-T02 | #43 branch | `embedder_contracts.py no-input-disconnect --expect pass`, 5 runs | Linux, GCC 16, loopback | 5 of 5 pass: in each case player 2 reaches frame 120 with one disconnect and the reference checksum |
| M0-T01, M0-T02 | Reproduction commit (contract, no fix) | `embedder_contracts.py no-input-disconnect --expect master-failure`, 5 runs | Linux, GCC 16, loopback | 5 of 5 `master-failure`: all three cases stop player 2 at `sync.cpp:246` |
| M0-T01 | Harness draft | The same with player 1 leaving after a fixed 300 ms | Linux, GCC 16 | The `goodbye` case failed once: player 2 never reached RUNNING (a lost first sync packet is retried after up to 2000 ms); player 1 now waits until player 2 is playing |
| M0-T03 | #43 branch | `sync_contract` | Linux, GCC 16 | Pass, on `master` too: it guards the facts the fix relies on |
| Discovery | Frame Perfect `6d33b9d` | `session_no_input_disconnect` (sync-only proxy filter) | Linux, vendored GGPO | `ASSERT` in `sync.cpp` `FindSavedFrameIndex`, 3/3 runs |

## CI runs

| Head | Linux | Windows | MinGW | macOS | Android | E2E | NAT | Sanitizers |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |
| `1cba857` | [pass](https://github.com/irregularthanis/ggpo-next/actions/runs/50901038838) | [pass](https://github.com/irregularthanis/ggpo-next/actions/runs/50901038797) | [pass](https://github.com/irregularthanis/ggpo-next/actions/runs/50901038928) | [pass](https://github.com/irregularthanis/ggpo-next/actions/runs/50901038804) (no macOS runner, excused) | [pass](https://github.com/irregularthanis/ggpo-next/actions/runs/50901038744) | [pass](https://github.com/irregularthanis/ggpo-next/actions/runs/50901038738/job/157277187095) (attempt 2; attempt 1 failed only on a Tailscale connect timeout between two macOS runners in `vectorwar-macos-macos`, which passed on attempt 2) | [pass](https://github.com/irregularthanis/ggpo-next/actions/runs/50901038728) | [Linux failed](https://github.com/irregularthanis/ggpo-next/actions/runs/50969271129) on `goodbye_contract` and `app_message_contract` only, the test-buffer bug #69 fixed; Windows and Android passed |
| `c113684` (rebased onto #69) | [pass](https://github.com/irregularthanis/ggpo-next/actions/runs/50976288945) | [pass](https://github.com/irregularthanis/ggpo-next/actions/runs/50976288956) | [pass](https://github.com/irregularthanis/ggpo-next/actions/runs/50976288798) | [pass](https://github.com/irregularthanis/ggpo-next/actions/runs/50976288863) (no macOS runner, excused) | [pass](https://github.com/irregularthanis/ggpo-next/actions/runs/50976288803) | [pass](https://github.com/irregularthanis/ggpo-next/actions/runs/50976288820/job/157381085012) (macOS peer build had no runner, excused) | [pass](https://github.com/irregularthanis/ggpo-next/actions/runs/50976288908) | [pass](https://github.com/irregularthanis/ggpo-next/actions/runs/50976327724): Linux ASan + UBSan, Windows MSVC ASan, Android ASan + UBSan |
