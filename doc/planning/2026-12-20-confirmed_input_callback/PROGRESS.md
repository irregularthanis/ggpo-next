# Confirmed input validation

Status: Draft · [PRD](PRD.md) · [TECH_PLAN](TECH_PLAN.md)

## Contents

- [Tasks](#tasks)
- [Evidence](#evidence)
- [Timing](#timing)
- [Decisions](#decisions)

## Tasks

- [x] Reproduce late registration rejection on two local UDP peers.
- [x] Add opt-in [public API](../../../src/include/ggponet.h) and export records.
- [x] Check ordered delivery, forced rollback and recovery in the [test](../../../tests/smoke/confirmed_input.cpp).
- [x] Document the [application workflow](../../DeveloperGuide.md#using-state-and-inputs-for-synchronization).
- [ ] Collect upstream CI results and maintainer feedback.
- [x] Merge the 1.1.0 release locally, retaining all four original PR commits.
- [x] Add a failing boundary test for 10–18 byte inputs and expand the callback copy.
- [ ] Requalify Windows x64, Linux x64 and Android ARM64 on the merged base.

## Evidence

| Target | Check | Result | CI |
| --- | --- | --- | --- |
| Windows x64 | Standalone Release, loopback | 3,000 frames, 375 rollback steps, final states equal | Local |
| Linux x64 | CTest confirmed_input_contract | Passed, 3,000 confirmed frames | Local |
| Android ARM64 | Native executable on hardware | 3,000 frames, 375 rollback steps, final states equal | Local |
| Repository rules | Python unittest discovery | 87 tests, 12 skipped, no failures | Local |
| Windows x64, 1.1.0 integration | `confirmed_input_limits` before fix | Exit 1: callback rejected the supported width | Local, 2026-12-28 |
| Windows x64, 1.1.0 integration | 70 CTests, plus focused rerun after fixing PATH and documentation | 67 passed; three CMake configuration contracts fail on Windows Ninja/Clang GNU frontend (default Debug and dual-library output collision). Runtime contracts passed. | Local, 2026-12-28 |
| Android ARM64, 1.1.0 integration | NDK r30/API 30; 13 selected native contracts on Moto Edge 50 Pro | All passed; confirmed-input loopback: 3,000 frames, 375 rollback steps, final states equal. Not a crossplay or game performance measurement. | Local, 2026-12-28 |

## Timing

Linux x64 loopback, Release, pinned to one core, medians of three interleaved runs
of 3,000 steps per variant. Two players, 375 delayed inputs per run. Timings in
microseconds include both peers and polling, excluding reader work. The local
timing harness varied the number of simulated cursors and recorded prediction-step
medians separately. The rollback column includes all work on those steps.

| Version | p50 | p95 | Rollback step p50 |
| --- | ---: | ---: | ---: |
| b2a0cf0, disabled | 28.413 | 42.037 | 28.945 |
| Proposed, disabled | 28.022 | 41.115 | 29.305 |
| One reader | 28.796 | 42.522 | 29.183 |
| Six readers | 28.601 | 42.401 | 29.084 |

Windows pinned control p50/p95 was 71.2/77.9 compared with 71.1/78.5 disabled.
The enabled case had higher variance (median 79.3/107.4, p95 range 75.6–153.0).
These local timings cannot establish WAN latency or transport throughput. No new
GGPO packets or per-reader SDK buffers are added. The two-peer example copies
four bytes per confirmed frame, 240 bytes/s at 60 Hz before any external framing.
Viewer stalls and drops are simulated. No live spectator socket is added.

## Decisions

| Question | Recommendation | Decision |
| --- | --- | --- |
| Test coverage | Keep the standalone contract and existing native spectator restrictions. | Maintainer review |
| 1.1.0 integration | Preserve the four original commits and update this Draft PR, without changing admission or wire messages. | Enhanced owner requested 2026-12-28; upstream review pending |
