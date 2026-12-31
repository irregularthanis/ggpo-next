# Confirmed input validation

Status: Draft · [PRD](PRD.md) · [TECH_PLAN](TECH_PLAN.md)

## Contents

- [Tasks](#tasks)
- [Evidence](#evidence)
- [Timing](#timing)
- [Decisions](#decisions)
- [Published downstream integration and upstream update, 2026-12-31](#published-downstream-integration-and-upstream-update-2026-12-31)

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

## Published downstream integration and upstream update, 2026-12-31

The 1.1.0 merge and full-width callback contract are ready for the existing
PR #67. Commits `19a8404`, `c4778fc`, `e13f456` and `38c4f94` remain ancestors;
the merge is `77c082a` and the explicit C++11 boundary-target requirement is
`64c9147`. The contribution changes only the callback, exports, tests and
documentation relative to upstream 1.1.0. Enhanced-specific rollback-window,
EOS, build-system and portable snapshot adaptations are not part of this PR.

The already recorded native feature checks are reused rather than rerun for
this documentation/publishing step. The original timing table above measures
the pre-1.1.0 baseline and must not be presented as a fresh 1.1.0 benchmark.
In the downstream integration, the three Windows CMake failures described
above were subsequently corrected and all ten affected build/CI contracts
passed; those separate build-system changes are excluded from this branch.
Clean upstream CI on the new PR head remains independently reportable.

[HD Remix Enhanced 0.70.0](https://github.com/BTr-RJ/HDRemixEnhanced/releases/tag/v0.70.0)
is now published. Its retained integration evidence includes Android/Linux
Relay (6,538 frames, 215 checksums, no divergence) and three-platform
host/viewer rotation (10,771 combatant frames, 356 checksums, no divergence).
These are downstream application results, not a benchmark of this isolated
callback patch or proof that native spectator admission now supports late
registration. The application still owns admission, state, catch-up and transport.

Windows/Linux comparisons cover Balanced direct and impaired High Latency
Relay, with whole-process CPU/RSS, pacing, restore/replay counts and available
traffic counters. Poll timing includes network and rollback work; pure rollback
CPU and complete bidirectional baseline traffic were not isolated. Android's
final offline matched-scene observation is likewise not a statistical gain claim.
The bounded records are linked in the downstream
[release documentation](https://github.com/BTr-RJ/HDRemixEnhanced/blob/v0.70.0/docs/RELEASE-NOTES-v0.70.0.md).

A historical downstream spectator mismatch at frame 1020 did not reproduce
under the recorded sequence. No causal fix is claimed for it. Keep it separate
from the subsequent full-state reconstruction and successful rotation evidence.
The downstream POCO F6-specific exit report and new physical-gamepad hiding
coverage also remain unconfirmed; neither is evidence about this callback API.
This PR remains Draft for maintainer review and does not close issue #60.
