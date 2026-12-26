# PROGRESS — Embedder support

Status: M0–M5 merged (#44–#51), M6-T01 and M6-T02 in #96, M6-T06 in #97, U-T05 in #98; `v1.1.0` published on 2026-12-26 (M6-T03); open: M6-T04 (Frame Perfect's plan, in review), M6-T05 (macOS)

[Product brief](PRD.md) · [Technical plan](TECH_PLAN.md)

## Contents

- [Milestones](#milestones)
  - [M0: Decisions and reproduction](#m0-decisions-and-reproduction)
  - [M1: Delay increase and Windows receive (depends: M0)](#m1-delay-increase-and-windows-receive-depends-m0)
  - [M2: Diagnostics and SyncTest (depends: M0)](#m2-diagnostics-and-synctest-depends-m0)
  - [M3: Graceful close (depends: M0)](#m3-graceful-close-depends-m0)
  - [M4: Application messages (depends: M0)](#m4-application-messages-depends-m0)
  - [M5: Release packaging (depends: M0)](#m5-release-packaging-depends-m0)
  - [M6: Release 1.1.0 (depends: M1–M5 and #43)](#m6-release-110-depends-m1m5-and-43)
  - [Upkeep](#upkeep)
- [Evidence ledger](#evidence-ledger)
- [CI runs](#ci-runs)

## Milestones

```mermaid
flowchart LR
    M0["M0 #45"] --> M1["M1 #47"] --> M2["M2 #48"] --> M3["M3 #49"]
    M3 --> M4["M4 #50"] --> M5["M5 #51"] --> D["docs #52"] --> M6["M6 v1.1.0"]
    W2["W2 #43"] --> M6
    classDef merged fill:#d4edda,stroke:#28a745
    classDef review fill:#fff3cd,stroke:#d39e00
    class M0,M1,M2 merged
    class M3,M4,M5,D review
```

Green: merged. Yellow: in review. M1 to M5 are independent; the stack only
fixes the order in which they land.

### M0: Decisions and reproduction

- [x] M0-T01: Record D1–D7 ([decisions](TECH_PLAN.md#decisions)): all
  recommendations accepted on 2026-12-14.
- [x] M0-T02: Two-peer contract raising the delay mid-match
  (`embedder_delay-increase`); on `master` the sender stops in the
  `udp_proto.cpp` `ASSERT` or the peers desynchronize.
- [x] M0-T03: SyncTest contract with a forced mismatch
  (`embedder_synctest-mismatch`); on `master` the mismatch is reported, the
  session continues and `synclogs/` gets two files per frame. D2 revised.
- [x] M0-T04: Two-peer close contract (`embedder_close-notice`); on
  `master` the peer is reported disconnected only at the timeout.

The contracts run with `--expect master-failure` until their fix lands:
M1-T01, M2-T02 and M3-T01 switch them to `--expect pass`. Delay increase and
SyncTest join the Windows lanes then, because on `master` they stop in a
modal dialog there.

### M1: Delay increase and Windows receive (depends: M0)

- [x] M1-T01: W1: send the padded frames before the new input; M0-T02
  passes and now runs on Windows too; input-queue unit contract
  (`TestDelayIncreasePadding`).
- [x] M1-T02: W8: `SIO_UDP_CONNRESET` off and the receive loop keeps reading,
  up to 16 failed receives per poll; portable contract
  `udp_receive_contract` on the fake platform. The native Windows contract
  checks `RECEIVE_FAILED`, so it lands with the handler in M2-T01.

### M2: Diagnostics and SyncTest (depends: M0)

- [x] M2-T01: W3: `ggpo_set_diagnostic_handler`; assertions, failed sends,
  failed receives and SyncTest mismatches reported; network kinds
  rate-limited (first 10, then every 100th). Contracts:
  `diagnostics_contract`, `diagnostics_assert_suppressed_contract`,
  `diagnostics_assert_default_contract`. The native W8 contract
  (`*_native_receive_contract`, moved from M1-T02) checks the fix itself: a
  send to a closed port must not fail the next receive. With
  `SIO_UDP_CONNRESET` off, Windows no longer raises the error that
  `RECEIVE_FAILED` would report, so the planned check could not be met.
- [x] M2-T02: W4: `ggpo_get_synctest_result`, `ggpo_set_synctest_logging`
  (off by default, D3); M0-T03 passes on every platform, with the result
  checked; `*_synctest_logging_opt_in` proves the logs still work when on.
- [x] M2-T03: D1 revised (2026-12-20): the POSIX `stderr` line is written
  even when the handler suppresses the UI; a failed `ASSERT` exits with
  `EXIT_FAILURE`; `ggpo.debugger.wait` stops a POSIX process for a debugger.
  Contracts: `diagnostics_assert_{suppressed,default}_exit`,
  `*_native_assert_{suppressed,default,debugger_wait}`,
  `*_synctest_mismatch_trace`.

### M3: Graceful close (depends: M0)

- [x] M3-T01: W5: `SayGoodbye` on every running player endpoint when
  `ggpo_close_session` runs (spectator endpoints unchanged, as in patch 5);
  M0-T04 passes; `goodbye_contract` checks three `Input` messages with the
  bit and consecutive sequence numbers on the wire.
- [x] M3-T02: Harness consequence (decided 2026-12-15): a disconnect after a
  peer has played its frames is no longer "unexpected". The peer smoke and
  Vector War headless count `unexpected_disconnects` only until the target
  frame, since a peer that closes first now notifies the others at once;
  `result_schema.py` is unchanged. The close contract checks that the
  observer's count stays 0.

### M4: Application messages (depends: M0)

- [x] M4-T01: W6 wire: type 8 with patch 7's offsets (channel 5, tag 6,
  len 8, data 10), validated (`len <= 640`, exact size) and dispatched;
  `app_message_contract` checks the bytes, malformed packets, the 16-message
  queue and that nothing is sent or kept while disabled. The vectors are a
  separate test because the frozen packet layout must stay identical.
- [x] M4-T02: W6 API: `ggpo_enable_app_messages`, `ggpo_send_app_message`
  (one player or `GGPO_INVALID_HANDLE` for every enabled one),
  `ggpo_poll_app_message` (round-robin across players),
  `GGPO_MAX_APP_MESSAGE_BYTES`; `app_message_api_contract` for every error
  code; `embedder_app-messages` between real peers: every message arrives
  with the right sender and content, the checksum equals a run without
  messages, and with one side disabled nothing gets through. The peer runs
  as a separate `*_app_peer_smoke` build: the plain peer smoke imports only
  the frozen ABI, because the Windows gate runs it against the baseline DLL
  (a binary that imports the new calls fails to load there, 0xC0000139).

### M5: Release packaging (depends: M0)

- [x] M5-T01: W7 Linux: release image at the D6 floor; glibc ceiling audit in
  the release job. `docker/linux-release/Dockerfile` (Ubuntu 22.04) and
  `--max-glibc 2.35`, applied to `libGGPO.so` and to the installed-consumer
  programs (`audit_linux_sdk.py --consumers`), which covers `libGGPO.a`.
- [x] M5-T02: W7 Android: pinned NDK (D7) recorded in the package; a
  minimum-NDK consumer build in the release checks. NDK `27.3.13750724`,
  `TOOLCHAIN.txt` at the archive root, consumers built for every ABI from the
  extracted archive. r27 needs `ANDROID_SUPPORT_FLEXIBLE_PAGE_SIZES=ON` to
  keep the 16 KB LOAD alignment the audit requires (r28+ defaults to it).
- [x] M5-T03: found by the dispatched release runs: the MinGW validation
  unzips the archive, but setup-msys2 never installed `unzip`, so the x86 job
  failed with exit 127; `unzip` is now installed.

### M6: Release 1.1.0 (depends: M1–M5 and #43)

- [x] M6-T01: Exports baselines and ABI checks list the additions (the
  manifests already held the 23 `ggpo_*` functions; the Linux baseline
  README said 16); version
  `1.1.0` in `project()`, and the 37 hard-coded `1.0.0` file names in each
  Developer Guide (downloads, `libGGPO.so.1.0.0`, `libGGPO.1.0.0.dylib`,
  the APK) follow it; `test_release_version.py` ties both to `project()`.
- [x] M6-T02: Docs: `API.md`, `Networking.md` (type 8) and `Testing.md`
  were already current; `Synchronization.md` gains "Frame delay" (padding
  when raised, dropped input when lowered).
- [x] M6-T03: Release notes (D1, D3 and D4 behavior changes called out:
  assertion exit status 1, POSIX `stderr` line under a handler,
  `ggpo.debugger.wait`; #43: a player disconnected before any input no
  longer stops the others); tag and packages. The notes open with a short
  "What changes in 1.1.0" section that links the Developer Guide's
  "Upgrading from 1.0.0" table; the next release replaces that section (D8).
  Published on 2026-12-26: the owner tagged `v1.1.0` on `f298c22` and
  created the release by hand, with the notes and a grouped list of the
  pull requests. The release run found the release and uploaded the
  packages, as for 1.0.0, so neither GitHub's generated list nor the
  "Not in this release" line of D10 is on the page. The macOS SDK and
  Vector War for macOS were not built (no runner; cancelled).
- [ ] M6-T04: Frame Perfect's migration plan takes `v1.1.0`; no notice to
  Frame Perfect beyond that (owner, 2026-12-26). In review:
  [Frame-Perfect-BR#8](https://github.com/Frame-Perfect-BR/frame-perfect-rollback-netcode/pull/8)
  pins the tag, the commit and the source archive's SHA-256, marks its M1
  done, and records the chat on application messages as an open decision.
- [ ] M6-T05: macOS CI is excused for now (D9). After
  [run 51261350254](https://github.com/irregularthanis/ggpo-next/actions/runs/51261350254)
  (#89 stacked on #88, 2026-12-23 05:59 UTC; arm64 tests passed, Intel
  failed on the Python path #89 fixes) no macOS runner started until
  [run 51887047738](https://github.com/irregularthanis/ggpo-next/actions/runs/51887047738)
  (#97 on `master`, 2026-12-26): both Intel test jobs passed the 68 library
  and runtime tests and failed the 8 build contracts on the arm64 machine's
  CMake path, fixed in #98 (U-T05). #98 has not run on macOS yet: on its
  merge
  ([run 51901130524](https://github.com/irregularthanis/ggpo-next/actions/runs/51901130524))
  the arm64 universal build got no runner, and GitHub's notice on the job
  reads "Due to capacity constraints, jobs targeting macOS arm64 runners may
  experience longer queue times". The arm64 test jobs of run 51887047738
  got no runner either. Since D10 the release publishes without the macOS
  packages when they cannot run; this task closes when a `master` run passes
  on all four macOS runners.
- [x] M6-T06: A tag publishes the other platforms when the macOS package
  jobs get no runner or the owner cancels them (D10): `--scope release` in
  `runner_availability.py`, the publish job's gate, and a release-text line
  naming what is missing.

### Upkeep

- [x] U-T05 (2026-12-26): the first macOS runners since 2026-12-23 ran
  `master`'s tests (run 51887047738). Both Intel runners failed all 8 build
  contracts on `/opt/homebrew/bin/cmake`, the arm64 build machine's CMake baked
  into CTest's files; the other 68 tests passed. The contracts now take
  `GGPO_TEST_CMAKE` and the compilers from the cache, and the macOS workflow
  passes `cmake`, `cc` and `c++` (#98, contract section `test-tools`).
- [x] U-T03 (2026-12-21): `goodbye_contract` and `app_message_contract`
  read sent packets into `char` arrays smaller than `UdpMsg` (256 and 1024
  bytes against 4128) and called members through them; the weekly Linux
  sanitizer run (Clang 18, UBSan object-size check) failed both. Each test now
  reads into a whole `UdpMsg`. Test code only; the library is unchanged.
- [x] U-T01 (2026-12-20): the trio and the stack's pull request descriptions
  follow [`AGENTS.md`](../../../AGENTS.md): diagrams, before-and-after code,
  recommendations in the Decisions table, CI run links, an "ABI and API"
  section in every description.
- [x] U-T02 (#52): README and Developer Guide (English and Japanese) say
  that 1.0.0 is the last version with parity with the original GGPO; the
  README lists the 1.1.0 embedder features; the Developer Guide gains
  "Upgrading from 1.0.0", with one row per 1.1.0 change (M1–M5, the D1
  revision, and #43's fix for a player disconnected before any input); the README's ABI bullet matches the gate as changed in #48.
  Feeds M6-T03's release notes.
- [x] U-T04 (#52, 2026-12-22): a documentation pass against the code before
  1.1.0. The READMEs give the Linux floor (glibc 2.35: Ubuntu 22.04, Debian 12,
  Linux Mint 21, SteamOS), list every 1.1.0 change and link the upgrade guide;
  the Developer Guides show how to build release-equivalent Linux packages;
  API.md's 28 source links point at the current lines, its Vector War snippets
  match the sample, and it documents when `ggpo_log` writes and lowering the
  frame delay; Networking.md gives every message type and the `Input` fields;
  Build.md, Overview.md, Runtime.md, Portability.md, Testing.md,
  CIWorkflows.md and the Terraform README match the code and workflows; the
  READMEs without a contents list have one.

## Evidence ledger

| Task | Commit / artifact | Command / method | Environment / input | Result |
| --- | --- | --- | --- | --- |
| M6-T03 | `v1.1.0` (`f298c22`), [release run 51927644119](https://github.com/irregularthanis/ggpo-next/actions/runs/51927644119) | `gh release download v1.1.0`, then `sha256sum -c SHA256SUMS`; `tar -tzf` of the Linux SDK; the two upgrade links at the tag | GitHub | 12 packages and `SHA256SUMS`, every checksum matches; `libGGPO.so.1.1.0` in the Linux SDK; both upgrade links resolve (200); the macOS jobs cancelled with no runner, as D10 allows |
| U-T05 | `fix/macos-intel-test-tools` | Run 51887047738, both Intel test jobs' logs; `cmake_contract.py -- test-tools` against `master`'s `tests/CMakeLists.txt`, then this branch; `test_macos_test_tools`; `ctest -j12` | GitHub (macos-15-intel, macos-26-intel); Linux, GCC 16 | On GitHub 68 of 76 pass, the 8 build contracts fail with `FileNotFoundError: '/opt/homebrew/bin/cmake'`. Locally the section fails on `master` (every contract runs `/usr/bin/cmake`, `/usr/bin/cc`) and the rule test fails 7 checks; both pass after; 77 of 77 tests pass |
| M6-T06 | `ci/release-excuse-macos` | `ReleasePackages` (`test_runner_availability`) and `PublishWithoutMacOS` (`test_release_packaging`) against `master`'s script and workflow, then this branch; the notes and checksum steps run under bash with no, one and both macOS files; `python3 -m unittest discover -s .github/ci/tests` | Linux | On `master` the owner-cancel case fails (the other release cases already pass through the generic rule) and all 6 workflow cases fail or error; all pass after. The notes name both, one or no missing packages; `SHA256SUMS` lists only the files present |
| M6-T01–T03 | `release/1.1.0` | `test_release_version` against `master`'s docs, then this branch; `python3 -m unittest discover -s .github/ci/tests`; `ctest -j12` in a Debug build at 1.1.0; `cmake --install`, then `audit_linux_sdk.py` | Linux, GCC 16 | On `master` 3 of 4 cases fail (no release section, no tag links, the README's 16); all pass after. 76 of 76 tests pass. Installed: `libGGPO.so.1.1.0`, soname `libGGPO.so.1`, 23 `ggpo_*` exports, CMake package version 1.1.0 |
| U-T04 | `docs/upstream-parity-notice` | Three read-only reviews (user docs, architecture docs, testing and CI docs) against `src/`, the workflows and `tests/CMakeLists.txt`; every finding checked against the code before editing; anchors rendered through the GitHub markdown API | — | 41 findings: 38 fixed here; the version bump moved to M6-T01; the Japanese guide's translation note left where it is; `ggpo_client_chat` is code only. Code and workflow follow-ups for separate pull requests: stale comments in `ggponet.h` (`quark.log`, frame delay), the undeclared `ggpo_client_chat` export, the Android sanitizer job not halting on UBSan findings, unlabelled `cross_host_*` tests, and the stale `container_image` input text in `deploy-matchmaking.yml`; all five fixed in [#72](https://github.com/irregularthanis/ggpo-next/pull/72) ([trio](../2026-12-22-pre_1_1_0_cleanup/PROGRESS.md)). 0 broken links or anchors in the 16 files checked |
| U-T03 | `fix/test-udpmsg-buffers` | `goodbye_contract`, `app_message_contract` under ASan + UBSan, `UBSAN_OPTIONS=halt_on_error=1`; the full suite under the same options | Linux, Clang 23 and GCC 16 | On `master` both fail with "insufficient space for an object of type 'UdpMsg'" under Clang (GCC does not flag it), as in [run 50829052155](https://github.com/irregularthanis/ggpo-next/actions/runs/50829052155); with the fix both pass under both compilers, and the full suite passes under Clang, 55 of 55 |
| Discovery | Frame Perfect `454a593`; ggpo-next `e5a8b79`, `v1.0.0` | Frame Perfect's ROM-free suite and its `LOCAL-PATCHES.md`, read against ggpo-next sources | Linux | Patches 1, 2, 6 (send), 8 and packet validation already in ggpo-next; 3, 4, 5, 7 and 9 missing; the disconnect-before-input crash is #43 |
| Discovery | ggpo-next `v1.0.0` release assets, `SHA256SUMS` checked | `readelf`, `nm`, `objdump` on each package | Linux | Linux `libGGPO.a` references `__isoc23_strtol` and `libGGPO.so` needs `GLIBC_2.38`; Android built with NDK r30 at API 21; MinGW with MSYS2 gcc 16.2 (MSVCRT) |
| Discovery | Frame Perfect vendored `udp_msg.h` against ggpo-next `udp_msg.h` | `diff` | — | Types 0–7 identical and packed; only type 8 (patch 7) differs |
| M0-T02 | `test/embedder-support-m0` on `7555dba` | `embedder_contracts.py delay-increase`, 10 runs | Linux, GCC 16, loopback | `master-failure` every run: 8 sender `ASSERT`, 2 desyncs; the same pair without the delay change passes |
| M0-T03 | `test/embedder-support-m0` on `7555dba` | `embedder_contracts.py synctest-mismatch` | Linux, GCC 16 | 31 mismatches reported (frames 30–60), all 60 frames run, 120 files in `synclogs/` |
| M0-T04 | `test/embedder-support-m0` on `7555dba` | `embedder_contracts.py close-notice`, disconnect timeout 5000 ms | Linux, GCC 16, loopback | Disconnect reported 4903–4905 ms after close |
| M1-T01 | `fix/embedder-delay-increase` | `embedder_contracts.py delay-increase --expect pass`, 20 runs; delay 0→7 at frame 200 and 0→2 at frame 50 on both peers | Linux, GCC 16, loopback | 20 of 20 pass; both extra cases finish with equal checksums |
| M1-T02 | `fix/embedder-delay-increase` | `udp_receive_contract`, against the new loop and against `master`'s | Linux, GCC 16, fake platform | Passes; against `master`'s loop it fails 4 checks (a datagram behind an error waits for the next poll) |
| M2-T01 | `feat/embedder-diagnostics` | `diagnostics_*` contracts | Linux, GCC 16, fake platform | 250 failed sends and 250 failed receives each reach the handler 12 times; ASSERT reaches the handler once, then the default UI only when not suppressed, then exits |
| M2-T02 | `feat/embedder-diagnostics` | `embedder_contracts.py synctest-mismatch --expect pass`; opt-in run | Linux, GCC 16 | Result `mismatches=31 first=30`, handler called 31 times, 0 files by default; 120 files with logging on |
| M2-T03 | `feat/embedder-diagnostics` | `ctest` (full) | Linux, GCC 16 | 56 of 56 pass. With `exit(0)` and a suppressible `stderr` line restored, the 6 new cases fail and the 2 existing assertion cases still pass |
| M5 | `feat/embedder-release-packaging` | `test_release_packaging.py` (in `ci_area_rules_contract`); dispatched `release-packages.yml` runs [50120224030](https://github.com/irregularthanis/ggpo-next/actions/runs/50120224030), [50123712826](https://github.com/irregularthanis/ggpo-next/actions/runs/50123712826), [50127225707](https://github.com/irregularthanis/ggpo-next/actions/runs/50127225707) | Ubuntu 22.04 container; NDK r27; Windows MSVC and MinGW | Final run: every SDK and app package passes except macOS (runners unavailable, cancelled); Linux SDK and consumers within glibc 2.35; the first runs caught the r27 4 KB alignment and the missing `unzip` |
| M4 | `feat/embedder-app-messages` | `app_message_contract`, `app_message_api_contract`, `embedder_contracts.py app-messages` (10 runs); `ctest` with Vector War headless | Linux, GCC 16, fake platform and loopback | 8+8 messages delivered every run, checksum equal to the plain run, none through a disabled player; 50 of 50 pass |
| M3-T01 | `feat/embedder-graceful-close` | `embedder_contracts.py close-notice --expect pass`; `goodbye_contract` | Linux, GCC 16, loopback and fake platform | Disconnect reported 1–2 ms after close (`master`: about 4900 ms); three goodbye packets with consecutive sequence numbers |
| M3-T02 | `feat/embedder-graceful-close` | `close-notice` with the harness fix removed, then restored | Linux, GCC 16 | Without it the observer counts the goodbye as unexpected and the contract fails; with it, 0 |
| M3 | `feat/embedder-graceful-close` | `ctest`, Vector War headless included | Linux, GCC 16 | 47 of 47 pass |
| M2-gate | `feat/embedder-diagnostics` `ae7b1ec` | `verify_windows_compatibility.ps1` | — | Decided 2026-12-15: the frozen Windows gate allows additions to exports and public layout; the packet layout stays identical |
| M2 | `feat/embedder-diagnostics` | `ctest` | Linux, GCC 16 | 43 of 43 pass, exports and public layout included |
| M1 | `fix/embedder-delay-increase` | `ctest` | Linux, GCC 16 | 38 of 38 pass |
| M0 | `test/embedder-support-m0` on `7555dba` | `ctest` | Linux, GCC 16 | 37 of 37 pass; `--expect pass` exits 1 for each contract |
| Discovery | Frame Perfect run 49171465112 | `e2e-tailscale.yml` | GitHub runners, Tailscale | 13 cross-machine pairs (Linux, Windows x64/x86, Android) and the NAT lab pass on the vendored GGPO: the baseline to keep |
| U-T02 | `docs/upstream-parity-notice` | GitHub contents API on the branch; link check | — | Anchors `compatibility-with-the-original-ggpo`, `オリジナルのggpoとの互換性` and `upgrading-from-100` render and match their links |

## CI runs

The last pull-request run of each milestone's final head, every required check
passing.

| Milestone | Pull request, head | Linux | Windows | MinGW | macOS | Android | E2E | NAT |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |
| M0 | #45, `c7a44b8` | [run](https://github.com/irregularthanis/ggpo-next/actions/runs/50588801867) | [run](https://github.com/irregularthanis/ggpo-next/actions/runs/50588801889) | [run](https://github.com/irregularthanis/ggpo-next/actions/runs/50588801913) | [run](https://github.com/irregularthanis/ggpo-next/actions/runs/50588801886) | [run](https://github.com/irregularthanis/ggpo-next/actions/runs/50588801900) | [run](https://github.com/irregularthanis/ggpo-next/actions/runs/50588801966) | [run](https://github.com/irregularthanis/ggpo-next/actions/runs/50588801875) |
| M1 | #47, `ca52a56` | [run](https://github.com/irregularthanis/ggpo-next/actions/runs/50638656668) | [run](https://github.com/irregularthanis/ggpo-next/actions/runs/50638656634) | [run](https://github.com/irregularthanis/ggpo-next/actions/runs/50638656723) | [run](https://github.com/irregularthanis/ggpo-next/actions/runs/50638656496) | [run](https://github.com/irregularthanis/ggpo-next/actions/runs/50638656722) | [run](https://github.com/irregularthanis/ggpo-next/actions/runs/50638656764) | [run](https://github.com/irregularthanis/ggpo-next/actions/runs/50638656544) |
| M2 | #48, `29e897c` | [run](https://github.com/irregularthanis/ggpo-next/actions/runs/50676794032) | [run](https://github.com/irregularthanis/ggpo-next/actions/runs/50676794004) | [run](https://github.com/irregularthanis/ggpo-next/actions/runs/50676794037) | [run](https://github.com/irregularthanis/ggpo-next/actions/runs/50676794039) | [run](https://github.com/irregularthanis/ggpo-next/actions/runs/50676793978) | [run](https://github.com/irregularthanis/ggpo-next/actions/runs/50676794017) | [run](https://github.com/irregularthanis/ggpo-next/actions/runs/50676793994) |
| M3 | #49, `dccdd08` | [run](https://github.com/irregularthanis/ggpo-next/actions/runs/50680156934) | [run](https://github.com/irregularthanis/ggpo-next/actions/runs/50680156882) | [run](https://github.com/irregularthanis/ggpo-next/actions/runs/50680156977) | [run](https://github.com/irregularthanis/ggpo-next/actions/runs/50680156953) | [run](https://github.com/irregularthanis/ggpo-next/actions/runs/50680156903) | [run](https://github.com/irregularthanis/ggpo-next/actions/runs/50680156944) | [run](https://github.com/irregularthanis/ggpo-next/actions/runs/50680157022) |
