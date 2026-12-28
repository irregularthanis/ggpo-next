# PROGRESS — Second repository audit before 1.1.0

Status: Merged (#80, #81, #83–#94, 2026-12-22 to 2026-12-23); every task done

[Product brief](PRD.md) · [Technical plan](TECH_PLAN.md)

## Contents

- [Milestones](#milestones)
- [Evidence ledger](#evidence-ledger)

## Milestones

- [x] M0-T01: Statuses and CI evidence for the 2026-12-22 trios; Decisions for
  `2026-12-19-e2e_pair_wait`; the internet_play deploy design after the pin.
- [x] M0-T02: Docs: HELLO reserved, automatic applies, sanitizer and Android
  lane scope, who runs secret-using jobs, deployment cleanup, CMake 3.15 for
  `cmake --install`, build options, the Android archive tree, ignored
  save/load results, spectator disconnect flags, handles per backend.
- [x] M0-T03: A table of contents in `tests/baseline/windows/README.md`.
- [x] M0-T04: Pull-request CI green: #80, 100 checks pass; only the two
  macOS jobs failed, cancelled with no runner.
- [x] M1-T01: Packets and peers: `Input` messages validated before use (A2);
  a spectator that stops acknowledging is disconnected (A1); spectators get
  the goodbye and a 5 s timeout (A7); timers compare elapsed time (A9); no
  interrupted event when the notice is due at the timeout (A9).
- [x] M1-T02: Arguments: `num_players`, SyncTest `frames`, input buffers and
  negative frame delays rejected (A3–A5, A9); app messages keep a departed
  player's handle (A9).
- [x] M1-T03: SyncTest: no copy from a null save (A8), saved frames freed,
  a frame counted once (A9); `UdpProtocol` frees its held-back packet; a log
  file that cannot be opened is skipped (A9).
- [x] M1-T04: GGPO's own random source; `DllMain` only in `GGPO.dll` (A6).
- [x] M1-T05: Tests (`robustness_contract`, new `public_api_contract` and
  `app_message_api_contract` cases, `<platform>_spectator_host_*`), each
  failing on the 1.0.0 code; docs (API, Networking, Testing, header comments,
  Developer Guide EN/JA).
- [x] M1-T06: Pull-request CI green: #81, 92 checks pass after a re-run of
  the Windows Vector War pair (a known flake, to be fixed in M5); only the two
  macOS jobs failed, cancelled with no runner.
- [x] M2-T01: Embedding guard and options; `GGPO_BUILD_SDK=OFF`;
  `BUILD_SHARED_LIBS` changes; `ggpo_check` dependencies; CMake 4 warnings
  (G1, B5, G7, B2, B6).
- [x] M2-T02: MSVC runtime, `/GL` and `/GS-`; PIC; hidden visibility
  (G2, G6, G11, G5, G9).
- [x] M2-T03: Packages: RPM in `lib64`, the DEB's `libc6` dependency,
  architecture, flat MinGW zips, absolute README links (G3, B4, G10, B3, G13).
- [x] M2-T04: Tests failing on `master` before each fix; CI checks for the
  Fedora RPM and the `/MT` consumer.
- [x] M2-T05: Docs: Developer Guide EN/JA (MSVC runtime, Debug prefixes,
  Android `GGPO_DIR`, C-only consumers, embedding, upgrade rows), Build,
  Testing, CI workflows.
- [x] M2-T06: Pull-request CI green: #84, 92 checks pass; the two macOS
  builds waited 15 min for a runner and failed (none acquired).
- [x] M3-T01: Rendezvous cleanup never fails and runs on cancellation (C1,
  C2); server routing and the Infrastructure filter (C3).
- [x] M3-T02: Harness timing: control timeout, release after a failed
  `prepare`, the public game's shared wait, the Android schema 2 timeouts,
  role 1's message (C5, D19).
- [x] M3-T03: A run cancelled by hand waives its macOS jobs (C6, D23); owner
  approval, `build_platform` (C6, D18); public game environments (C7).
- [x] M3-T04: Android SDL2 checksum, the `readelf` check, one suite run on
  Linux, spectator ports, the renamed test, AGENTS.md (D20).
- [x] M3-T05: Tests failing on `master` before each fix; docs (CI workflows,
  Testing, cross-platform testing, AGENTS.md).
- [x] M3-T06: Non-owner pull requests and the E2E gate: documented as
  skipped; running it for approved fork pull requests is deferred (D22).
- [x] M3-T07: Pull-request CI green: #85, every aggregate passes; the 30
  failed jobs are macOS jobs, cancelled by hand while waiting for a runner
  and waived (D23).
- [x] M4-T01: The server keeps its shape, size, availability domain and image
  (findings D1, D2; decision D3); moving back to A1 documented.
- [x] M4-T02: DuckDNS updates require `OK` (finding D3); the public game reads the
  deploy's `server_address`; destroy uses the pinned image; the summary shows
  the relay range.
- [x] M4-T03: Tests failing on `master` before each fix (D24, D25); docs
  (Terraform README, the pinned-image PRD).
- [x] M4-T04: Pull-request CI green: #86, all eight aggregates pass; the
  other lanes skipped (infrastructure only).
- [x] M5-T01: Server: `LEAVE`, the 2 s expiry, rate limits per client and per
  IP, the source cap, one sweep a second, rate-limited version errors (S1,
  S2, S4, S10; D26, D27).
- [x] M5-T02: Client: server full and rate limited (E1, D28), Cancel and
  `LEAVE` at every step (S9), the `MATCH` size (S14), the Windows clock
  (S11), GGPO's port probe (S12, D30).
- [x] M5-T03: Frontends: player and spectator bounds, headless ports (E2);
  the headless ready file.
- [x] M5-T04: Tests failing on `master` before each fix; docs (Matchmaking,
  Vector War, Testing, the server README, the internet_play trio, two trios'
  CI links; S3, S5–S7, S13; D29).
- [x] M5-T05: Pull-request CI green: #87, 100 checks pass; the two macOS
  builds were cancelled with no runner.
- [x] M6-T01: Connect status merge (F1); first frame, input size and
  input-while-syncing checks in the endpoint (F2–F4).
- [x] M6-T02: Event-queue and packet-size limits (F5, F6); 32 spectators
  (F7); SyncTest NULL input and the spectator frame guard (F9).
- [x] M6-T03: Frame delay: remote handles, the session maximum and
  `ggpo_set_max_frame_delay` (F8, D7, D8); export baselines.
- [x] M6-T04: Tests failing on `master` before each fix; sanitizer
  `FAIL_REGULAR_EXPRESSION`; unknown sections fail (F10).
- [x] M6-T05: Docs: API, Networking, Runtime, Testing, header and source
  comments, Developer Guide EN/JA (F10).
- [x] M6-T06: Pull-request CI green: #83, 92 checks pass; only the two
  macOS jobs failed, cancelled with no runner.

- [x] M7-T01: The unacknowledged history holds 128 frames (L1, D31).
- [x] M7-T02: A goodbye while synchronizing ends the endpoint (L2); a frame
  delay only for players added as local (L3); one disconnect event per
  player (L4, D32).
- [x] M7-T03: Tests failing on `master` before each fix.
- [x] M7-T04: Docs: Networking, API, Testing, the header comment, Developer
  Guide EN/JA.
- [x] M7-T05: Pull-request CI green: #88, 92 checks pass; the four macOS
  jobs were cancelled with no runner.
- [x] M8-T01: Owner approval as a ruleset; the workflow, script and tests
  removed; CI Workflows and Testing rewritten (B2, D33, D34).
- [x] M8-T02: The owner's OK, then the rulesets changed: `Owner approval`
  created, `Fork owner approval` dropped from the required checks.
- [x] M8-T03: The cancel annotation matched whole; 60-minute limits on the
  macOS jobs (B3).
- [x] M8-T04: The flavor reset documented and checked (B4, D35); the DEB's
  `libc6` compared (B5); `embed-mt` on MSVC (B7); B9 checked, unchanged;
  the macOS Intel runners' Python (found by #89's CI).
- [x] M8-T05: Pull-request CI green: #89, 49 checks pass (its earlier run
  found the Intel macOS Python path); then #91, below.
- [x] M9-T01: Server: limited `JOIN`s count (S1), no empty groups (S3),
  relay busy (S5, D37), `JOIN` after `LEAVE` (S6), fresh `WAITING` counts
  (S9); two changed expectations (D36).
- [x] M9-T02: Client: relay busy kept waiting, with its own timeout message.
- [x] M9-T03: Frontends: one command-line parser (S4, S8); the ready file
  (S7); the matchmaking port test (B10).
- [x] M9-T04: Docs: Matchmaking (S2, D38), Vector War, the server README,
  Testing, the internet_play trio (S9).
- [x] M9-T05: Pull-request CI green: #90 was stacked and tested nothing (the
  C1 that M11 fixed); #91 carried #89 and #90 to `master` with full CI: 99
  checks pass, the four macOS jobs cancelled with no runner.
- [x] M10-T01: Library: re-simulation from the first mispredicted frame on
  disconnect (L1, D39); a goodbye while synchronizing with the real magic
  (L2, D43); local input only for local handles (L3); spectator zeros (L4,
  D44); the time-sync bias documented (L5, D41).
- [x] M10-T02: Build: embedded output directories (B1, D45); the guides'
  Android command and RPM paths (B2, B3).
- [x] M10-T03: CI: E2E on every pull request, close and reopen after a
  retarget (C1, D40); waiting runs (C2); the manifest count (C3).
- [x] M10-T04: Samples: the matchmade sync deadline (S1, D42); shared LAN
  candidates (S2); the server README and internet_play plan as built (S3).
- [x] M10-T05: Tests failing on `master` before each fix; docs: Networking,
  API, Matchmaking, Vector War, CI Workflows, Cross-platform testing,
  Testing, Developer Guide EN/JA.
- [x] M10-T06: Pull-request CI green: #92, 100 checks pass; the 30 macOS jobs
  were cancelled by the owner, 28 of them with no runner.
- [x] M11-T01: CI: stacked pull requests fail their required aggregates
  (C1, D47); `AGENTS.md`'s close and reopen step; the E2E trigger and
  waiting-run docs (C2, C3).
- [x] M11-T02: Library: spectators get the input the game ran with (L1, D46).
- [x] M11-T03: Build: GGPO's output directories when the parent sets none
  (B1, D48); the internet_play status line (S1).
- [x] M11-T04: Tests failing on `master` before each fix; docs: CI
  Workflows, Testing, API, Developer Guide EN/JA.
- [x] M11-T05: Pull-request CI green: #93, 99 checks pass; the four macOS
  jobs were cancelled with no runner.
- [x] M12-T01: A parent's other configurations (F-1, D49); "Re-run all jobs".
- [x] M12-T02: `embed-tests` extended, failing on `master`; docs: Testing,
  CI Workflows, Developer Guide EN/JA.
- [x] M12-T03: Pull-request CI green: #94, 91 checks pass; the four macOS
  jobs were cancelled with no runner.

## Evidence ledger

| Milestone | Command | Platform | Result |
| --- | --- | --- | --- |
| M0 | Four read-only reviews of `master` at `dd7857f` | Linux | 66 findings (63 distinct); the severe ones re-checked against the code |
| M0 | `python3 -m unittest discover -s .github/ci/tests`; anchor check of every changed document | Linux | 134 tests pass; 0 bad anchors |
| M1 | `ctest -j2` in a Debug build with the fixes | Linux (GCC 16) | 66 of 66 pass (63 before, plus `robustness_contract` and the two spectator tests) |
| M1 | Each new section against the 1.0.0 library (`git stash` of `src/lib`, `ring_buffer.h` kept for `capacity()`) | Linux | `robustness_contract`: `input` and `queue` exit 1 on an assertion, `wrap` and `notify` fail their checks. `public_api_contract`: `limits` and `failed-save` crash (SIGSEGV), `inputs` fails 8 checks, `count-frames` counts the frame twice. `app_message_api_contract`: 3 checks fail. Spectator close and silent: no disconnect within 1 s and 8 s |
| M1 | The four new or extended test programs with `-fsanitize=address,undefined` | Linux | All pass; no leak or undefined-behaviour report |
| M1 | `python3 -m unittest discover -s .github/ci/tests` | Linux | 134 tests pass |
| M0, M1 | `gh pr checks 80` and `81`; the failed jobs' runner and steps | GitHub | #80: 100 pass, #81: 92 pass; both failures per PR are macOS jobs cancelled with no runner and no steps |
| M6 | Four read-only reviews of `master` at `13a3079` | Linux | 54 findings; the library ones re-checked against the code |
| M6 | `gh pr checks 83`; the failed jobs' runner and steps | GitHub | 92 pass; the two failures are macOS jobs cancelled with no runner and no steps |
| M2 | `ctest -j2` in a clean Debug build (CMake 4.3.5) | Linux (GCC 16) | 70 of 70 pass (66 before, plus four `cmake_<section>_contract`); configure prints no CMake warning |
| M2 | `cmake_contract.py` against `master`'s CMake files (`git stash` of the root, `src` and `tests` CMake files) | Linux | `embed`: `CMAKE_CONFIGURATION_TYPES` rewritten (configure error); `shared-libs`: the flavors stay, then the configure fails; `sdk-off`: configure fails at Vector War's `GGPO::GGPO`; `check-deps`: `ggpo_check` misses `ggpo_linux_app_peer_smoke` and `ggpo_linux_synctest_mismatch` |
| M2 | `verify_consumers.py` and `audit_linux_sdk.py` on an install of this branch, then of `master`'s `src/CMakeLists.txt` and header | Linux | Branch: all three linkages pass, 23 `ggpo_*` exports only, `Advanced Micro Devices X86-64`. `master`: the plugin fails to link (`recompile with -fPIC`); the audit reports internal exports (`BitVector_SetBit`, `Log`, …) |
| M6 | `ctest -j2` in a Debug build with the fixes | Linux (GCC 16) | 66 of 66 pass |
| M6 | Each new section against `master`'s library (`git stash` of `src/lib`, keeping `main.cpp`, `backend.h` and `udp_proto.h` so the tests build) | Linux | `robustness_contract`: `status`, `first-frame`, `size`, `syncing` fail their checks, `flood` and `sender` exit 1 on an assertion; the edited `input` checks fail. `public_api_contract`: `frame-delay` fails its checks, `spectators` exits 1 on an assertion, `synctest-null` crashes (SIGSEGV) |
| M6 | Whole suite with `-fsanitize=address,undefined` | Linux (GCC 16) | 58 of 58 pass; no sanitizer report |
| M2 | `gh pr checks 84`; the failed jobs | GitHub | 92 pass; the two macOS builds waited 15 min with no runner |
| M3 | `python3 -m unittest discover -s .github/ci/tests`; the `tests/e2e` modules as CTest runs them | Linux | 158 rule tests pass; `test_orchestration`, `test_result_schema`, `test_rendezvous_cleanup` and `test_public_multiplatform_game` pass |
| M3 | The same tests against `master`'s scripts and workflows (`git stash` of each fix) | Linux | Each new case fails: routing (3), push filter (2), cleanup (4 errors) and its steps (5), pair release (5), shared wait (1), schema 2 timeouts (1), `build_platform` (2), SDL2 (1), `readelf` and the Linux double run (3) |
| M3 | `CancelledByHand` and `test_run_cancelled_flag` against the old script and workflows | Linux | 6 errors and 1 failure in `CancelledByHand`, 2 failures in `test_run_cancelled_flag`; 164 rule tests pass after |
| M3 | Run 51229108503 (#85, `c25f920`), cancelled by hand while the macOS build waited | GitHub | Not waived: the `if: cancelled()` step was skipped (the aggregate started after the cancel), and the unexpanded, unlabelled test job counted as a failure. Now read from the "canceled by @irregularthanis" annotation; every macOS-workflow job counts as macOS; that run's jobs are a test fixture |
| M3 | `ctest -j2` in a Debug build; two `close` and one `silent` spectator run at once | Linux (GCC 16) | 70 of 70 pass; the three runs took separate ports and passed |
| M3 | `gh pr checks 85` | GitHub | 101 pass, 2 skipped (apply and the public game run on `master` only); the 30 failures are macOS jobs cancelled by hand, waived by both aggregates |
| M4 | `terraform fmt -check -recursive`, `terraform test` in each module (`hashicorp/terraform:1.9.8` in Docker) | Linux | Formatted; duckdns 3 of 3, host 19 of 19 (`host` 14, `placement_kept` 2, `placement_new_vm` 2, `placement_wrap` 1), prod 3 of 3 |
| M4 | The same tests with `master`'s `modules/host/main.tf` and DuckDNS template | Linux | `renders_name_and_self_updating_record` fails; `a_default_plan_keeps_the_fallback_placement_and_image` fails all 4 assertions; the other 18 pass |
| M4 | `python3 -m unittest discover -s .github/ci/tests`, then `test_matchmaking_deploy` with `master`'s template and workflows | Linux | All pass; the 5 new cases fail on `master` |
| M7 | Three read-only reviews of `master` at `1b416db` (library; build and CI; samples and server) | Linux | Library: L1–L6, L1–L3 re-checked against the code |
| M7 | `ctest -j2` in a Debug build (`build/audit`) | Linux (GCC 16) | 71 of 71 pass (70 before, plus `embedder_max-delay-raise`) |
| M7 | The new sections and contract against `master`'s library (`git checkout` of `src/lib`, tests kept) | Linux | `goodbye-syncing`: no disconnect; `disconnect-once`: a second event; `delay-handle`: the unadded slot's delay accepted and the maximum refused; `max-delay-raise`: the peers finish with different checksums |
| M8 | `python3 -m unittest discover -s .github/ci/tests` | Linux | Pass (the removed `test_owner_approval` no longer counts) |
| M8 | The new rule tests against `master`'s workflows and scripts | Linux | `test_macos_timeouts`: 6 jobs without a limit; `test_deb_glibc`: 4 errors (no `check_libc6`); the whole-message test: 3 failures |
| M8 | `cmake_shared-libs_contract`; `cmake_contract.py -- embed-mt` with GCC (the MSVC run is CI's) | Linux | Both pass; `embed-mt` exercises the section, the runtime check needs Visual Studio projects |
| M8 | #89's CI ([run 51261350254](https://github.com/irregularthanis/ggpo-next/actions/runs/51261350254)); `cmake_contract.py -- python` before and after the fix | GitHub, Linux | Both Intel macOS test jobs got runners: 35 of 71 tests "Not Run", `Unable to find executable: /opt/homebrew/.../python3.15`. Locally the bare `python3` passed in came out as `/usr/bin/python3.14`; with the fix, `python3` |
| M8 | `gh api repos/irregularthanis/ggpo-next/collaborators`, ruleset 26776893 | GitHub | The owner is the only collaborator; the ruleset has no bypass actors |
| M9 | `python3 -m unittest discover -s tests` in `services/matchmaking`, then `FourthAudit` with `master`'s `matchmaker.py` | Linux | 75 pass; on `master` all 5 new cases fail (the relay-busy one errors: no `ERROR_RELAY_BUSY`) |
| M9 | `ggpo_vectorwar_net_proxy_tool --client-errors`, then with `master`'s `vw_matchmaking.cpp` | Linux | Passes; on `master` relay busy re-sends every 500 ms and times out without the hint |
| M9 | `ctest -j2` in a Debug build (`build/audit`) | Linux (GCC 16) | 72 of 72 pass (71 before, plus `vectorwar_ready_file_contract`); Win32 is built only by CI |
| M8 | `gh api repos/irregularthanis/ggpo-next/rulesets` after the owner's OK (2026-12-23) | GitHub | Ruleset 30335022 `Owner approval` (one review, dismissed on push, the owner's role as bypass for pull requests); 26776893 keeps the seven `Complete …` checks; #91 merged through the bypass |
| M10 | Four read-only reviews of `master` at `c479ee9` (library; build; CI; samples and server) | Linux | 14 findings held up against the code; L1 reproduced with a scratch harness (`input_queue.cpp:91` assertion, exit 1; the same inputs with F at the last frame pass) |
| M10 | The new `robustness_contract` sections against `master`'s library | Linux | `disconnect-rollback` exits on the assertion; `goodbye-magic`, `local-input-handle`, `spectator-gap` fail their checks; the pass-4 sections still pass |
| M10 | `cmake_contract.py -- embed-output`, `embed`, `python` before and after B1 | Linux | `embed-output` fails on `master` (no shared GGPO in the parent's `out`); all three pass after |
| M10 | `test_doc_facts`, `test_gate_triggers` against `master`'s docs and workflows; `python3 -m unittest discover -s .github/ci/tests` | Linux | 3 and 1 failures on `master`; 178 rule tests pass after (171 before) |
| M10 | `ggpo_vectorwar_path_proxy_contract` with `master`'s `vw_path_proxy.cpp` | Linux | 0 bytes reach GGPO on `master`; passes after |
| M10 | `ctest -j2` in a Debug build (`build/audit`); `python3 -m unittest discover -s tests` in `services/matchmaking` | Linux (GCC 16) | 75 of 75 pass (73 at `c479ee9`, plus `cmake_embed-output_contract` and `vectorwar_path_proxy_contract`); 75 server tests pass. Win32 is built only by CI |
| M10 | #92's Windows x64 Debug job ([158854797074](https://github.com/irregularthanis/ggpo-next/actions/runs/51410962584/job/158854797074)); `robustness_test.cpp` built with `-fstack-reuse=none` and run under `ulimit -s 1024` | GitHub, Linux | `robustness_contract` SegFault in 0.01 s: two more 600 KB backends in `main` overflowed MSVC Debug's 1 MB stack. Reproduced on Linux (exit 139; `master`'s test passes); the new sections' backends moved to the heap, then passes, also with ASan and UBSan |
| M11 | Four read-only reviews of `master` at `b8e53d7` | Linux | 6 findings, each re-checked: C1 against #90's checks (all seven green on a stacked head); L1 with a scratch harness (frames 2–6: host p2=1, spectator p2=0); B1 by reading the code (Windows only), shown on Linux by `embed-tests` |
| M11 | `test_gate_triggers` with `master`'s workflows; `cmake_contract.py -- embed-tests`, `embed-output`, `embed`; `spectator-gap` with `master`'s library | Linux | 2 failures; `embed-tests` fails (library in `ggpo/src`, tests in `ggpo/tests`); `spectator-gap` fails 2 checks. All pass after |
| M11 | `ctest -j12` in a Debug build (`build/audit`); `python3 -m unittest discover -s .github/ci/tests`; the harness again; `robustness_test.cpp` with `-fstack-reuse=none` under `ulimit -s 1024` | Linux (GCC 16) | 76 of 76 (75 before, plus `cmake_embed-tests_contract`); 180 rule tests; spectator matches host on every frame; passes in 1 MB |
| M12 | One read-only review of #93 (`4c96f62`) | Linux | F-1 shown with a Ninja Multi-Config parent (`Debug;Release;RelWithDebInfo`): Release together, RelWithDebInfo apart; everything else in #93 consistent |
| M12 | `cmake_contract.py -- embed-tests` with Unix Makefiles and Ninja Multi-Config, before and after D49; the other sections; `ctest -j12` in `build/audit` | Linux (GCC 16) | Both generators fail "in RelWithDebInfo too" on `master` and pass after; `embed-output`, `embed`, `shared-libs`, `check-deps`, `python` pass; 76 of 76 |
| M5 | `python3 -m unittest discover -s tests` in `services/matchmaking`, then with `master`'s `matchmaker.py` | Linux | 70 pass; on `master` 9 fail and 3 error (12 of the 13 new cases) |
| M5 | `ggpo_vectorwar_net_proxy_tool --client-errors`, then with `master`'s `vw_matchmaking.cpp` and `.h` | Linux | Passes, clock 1 ms; on `master` all 5 scripted cases fail (server full after 30 s, 500 ms gaps, no `LEAVE`, wrong size accepted, cancel while binding ignored) |
| M5 | `vectorwar_headless_negative_contracts` with `master`'s `headless_main.cpp` | Linux | Port 70000 is accepted and the run hangs (10 s timeout); the unwritable ready file exits 1 with no output |
| M5 | `ctest -j2` in a Debug build (`build/audit`) | Linux (GCC 16) | 70 of 70 pass; the Win32 frontend and the Windows clock are built and tested only by CI |
| M5 | First CI run of #87 ([run 51240230211](https://github.com/irregularthanis/ggpo-next/actions/runs/51240230211)) | GitHub | The Android emulators failed `vectorwar_headless_negative_contracts`: the port check ran the Android binary on the host, not through `GGPO_TEST_LAUNCHER`. It now uses the launcher; the ready-file case is skipped there, since the launcher makes every `*_FILE` path writable. Windows lanes passed (Win32 frontend, performance-counter clock). armeabi-v7a hit a runner without AArch32 (`PER_LINUX32`), the known runner problem |
| M4–M12 | `gh pr checks` 86–94; each failed job's conclusion, runner and steps | GitHub | Every required `Complete …` aggregate passes. Every failure is a macOS job, cancelled: on #87–#91, #93 and #94 with no runner and no steps; on #92 by the owner after 28 waited with no runner (two E2E smoke jobs had started). macOS last got runners in [run 51261350254](https://github.com/irregularthanis/ggpo-next/actions/runs/51261350254) (#89, 2026-12-23 05:59 UTC): arm64 tests passed, Intel failed on the Python path that #89 then fixed. Nothing after that has run on macOS (M6-T05 of the embedder plan) |
