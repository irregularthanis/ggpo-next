# PROGRESS — Repository consistency pass before 1.1.0

Status: Merged (#73, #74, #75, 2026-12-22)

[Product brief](PRD.md) · [Technical plan](TECH_PLAN.md)

## Contents

- [Milestones](#milestones)
- [Evidence ledger](#evidence-ledger)

## Milestones

- [x] M0-T01: Header and `platform.h` comments: event codes, network stats,
  SyncTest, `disconnect_flags`, timeouts, diagnostics, spectator handles,
  "since 1.1.0" blocks.
- [x] M0-T02: API, Networking and Runtime docs, including the `main.cpp` and
  `ggponet.h` line links.
- [x] M0-T03: Build, Developer Guide (EN, JA) and Vector War: clang-cl and
  `/GL`, Android page-size flag, release image reproduction, archive names,
  glibc 2.39 for the Linux sample, APK build, bomb input, macOS `share/GGPO`.
- [x] M0-T04: Testing and CI workflows: routing, master pushes, aggregates,
  tables, workflow and CMake comments.
- [x] M0-T05: Terraform README and example tfvars.
- [x] M0-T06: Trio statuses and verified ticks; `AGENTS.md` wording.
- [x] M0-T08: `test_android_sanitizer_options.py` (from #72) used `/tmp/...`,
  which is not absolute on Windows, so `ci_area_rules_contract` failed on
  the Windows and MinGW lanes; the test now uses the host's temp directory.
- [x] M0-T07: Pull-request CI green.
- [x] M1-T01: SyncTest `Logv` override (falling back to the `ggpo.log` file
  when no `synclogs/` file is open), mismatch messages;
  [`synctest_log.cpp`](../../../tests/smoke/synctest_log.cpp).
- [x] M1-T02: Input-size limits in `ggpo_start_session`, `ggpo_start_synctest`,
  `ggpo_start_spectating`, P2P spectators and SyncTest input; new cases in
  `public_api_contract`.
- [x] M1-T03: CMake default build type and minimum version;
  [`default_build_type.py`](../../../tests/contract/default_build_type.py).
- [x] M1-T04: Small fixes found on the way: `Udp::Log` and `UdpProtocol::Log`
  passed formatted text as a format string; `Logv` reused a spent `va_list`;
  the stats log printed an `int` with `%.2f`; new `UdpMsg`s started with heap
  bytes in unused fields (new `protocol_contract` case); Vector War's
  performance monitor divided KiB/s by 8.
- [x] M1-T05: Pull-request CI green (full matrix through #75, which contains these commits).
- [x] M2-T01: Linux CI runs every Vector War test the docs list
  (`VECTORWAR_TREE_TESTS` in `build_in_container.py`).
- [x] M2-T02: Apple adapter routing, prefixed-test labels, Infrastructure paths;
  new cases in `test_affected_areas.py` and `test_test_labels.py`, and
  [`test_infrastructure_paths.py`](../../../.github/ci/tests/test_infrastructure_paths.py).
- [x] M2-T04: The APK release job checks SDL2's pinned sha256, like
  `build_sdl2.sh`; [`test_sdl2_pin.py`](../../../.github/ci/tests/test_sdl2_pin.py).
- [x] M2-T03: Pull-request CI green, including the Linux lanes with the new
  Vector War tests.

## Evidence ledger

| Milestone | Command | Platform | Result |
| --- | --- | --- | --- |
| M0 | Four read-only reviews of `master` at `97cdb29` | Linux | 79 findings; the ones used here re-checked against the code |
| M0 | `python3 -m unittest discover -s .github/ci/tests` | Linux | Pass |
| M0-T08 | #73's first Windows and MinGW runs ([51100902476](https://github.com/irregularthanis/ggpo-next/actions/runs/51100902476), [51100902553](https://github.com/irregularthanis/ggpo-next/actions/runs/51100902553)) | Windows, MinGW | `FAIL: test_existing_forwarding_is_unchanged`; fixed in the next commit |
| M1-T01 | `linux_synctest_log_lines` without the SyncTest change, then with it | Linux | Fails (`ggpo_log line missing`, and frames 21–29 printed as matching); passes: 11 mismatches, first 20, message names frame 20 |
| M1-T02 | `public_api_contract` without the limits, then with them | Linux | Fails; passes |
| M1-T03 | `default_build_type_contract` without the `properties.cmake` change, then with it | Linux (Ninja) | `CMAKE_BUILD_TYPE=''`, fails; `'Release'`, passes |
| M1-T04 | `protocol_contract` without the `UdpMsg` zeroing, then with it | Linux | 2 failures; passes |
| M1 | Release shared build with tests and Vector War, `ctest -j2` | Linux | 63 of 63 pass |
| M2-T01 | `ctest -N -R` with the new selection in a Vector War build, then those tests | Linux (host) | Selects the 7 tests; the 4 new ones pass |
| M2-T02 | `test_test_labels.py` without the schema2 label | Linux | Fails listing `${GGPO_SMOKE_PREFIX}_peer_schema2_loopback` only |
| M2-T02 | `test_infrastructure_paths.py` without the new paths | Linux | Fails listing the six missing paths |
| M2 | `python3 -m unittest discover -s .github/ci/tests` | Linux | Pass |
| M0-T07 | Checks on #73 at `5122cf6`; E2E run [51133180935](https://github.com/irregularthanis/ggpo-next/actions/runs/51133180935) | All | 100 pass, 4 skipped, 2 cancelled (macOS jobs that never got a runner, excused by the aggregate) |
| M1-T05 | #74 at `dc786ef` ran only the cheap checks (stack scope: 17 pass, 22 skipped); its commits ran the full matrix on #75 at `5f864eb`, E2E run [51138321788](https://github.com/irregularthanis/ggpo-next/actions/runs/51138321788) | All | 100 pass, 4 skipped, 2 cancelled (macOS, excused) |
| M2-T03 | #75 at `5f864eb`, same checks as above, including the Linux lanes with the Vector War tree tests | All | Pass |
| M2-T04 | `test_sdl2_pin.py` without the checksum step, then with it | Linux | Fails; passes |
