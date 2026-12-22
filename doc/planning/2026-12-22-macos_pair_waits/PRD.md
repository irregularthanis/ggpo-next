# PRD — Shorter macOS partner waits in the native E2E matrix

Status: Merged (#77, 2026-12-22)

[Technical plan](TECH_PLAN.md) · [Progress](PROGRESS.md)

## Contents

- [Motivation](#motivation)
- [Outcomes](#outcomes)
- [Out of scope](#out-of-scope)

## Motivation

Every completed run from 2026-12-08 to 2026-12-22 (up to 30 per workflow,
about 2,000 jobs), measured from each job's creation to its start:

| Runner | Jobs | Median wait | Mean wait | 90th percentile |
| --- | --- | --- | --- | --- |
| Linux x64 | 1,125 | 3 s | 49 s | 2.0 min |
| Windows | 396 | 52 s | 2.7 min | 5.0 min |
| Linux arm64 | 243 | 1.8 min | 4.7 min | 5.1 min |
| macOS Apple Silicon, when it started | 49 | 4 s | 3.2 min | about 5 min |
| macOS Intel (`macos-macos` pairs) | 18 | 46 min | 49 min | 101 min |

| E2E pairs | Pairs | Played | Never got a runner | Partner wait, median | Worst |
| --- | --- | --- | --- | --- | --- |
| Without macOS | 330 | 314 | 16 | 6 s | 3.9 min |
| With macOS | 42 | 10 | 32 | 8.9 min | 10.9 min |

In [`cross-platform-e2e.yml`](../../../.github/workflows/cross-platform-e2e.yml)
each macOS pair's other half holds its runner for 20 minutes while waiting.
Three macOS pairs in four never got a runner, so most of those 20 minutes buy
no result. The Intel `macos-macos` pairs need two Intel runners at once, the
slowest pool. Run [51105527614](https://github.com/irregularthanis/ggpo-next/actions/runs/51105527614)
(attempt 3) and master run
[51095384319](https://github.com/irregularthanis/ggpo-next/actions/runs/51095384319)
both had their partner halves waiting on macOS halves that never started.

## Outcomes

- A macOS pair whose macOS half never starts releases its partner's runner
  after 12 minutes (role 2) or 15 minutes (role 1) instead of 20.
- Every pair that played in the window above would still have played.
- Each `macos-macos` pair needs one Intel runner, not two, and still plays
  Intel against Apple Silicon.

## Out of scope

- The main (non-macOS) matrix keeps its 20-minute waits.
- Which pairs run on pull requests, and running macOS pairs only on `master`
  (options the owner declined).
- Stopping role 1's timer when role 2 connects: the owner chose a longer
  role 1 limit instead (D2).
- The excuse rules for a missing macOS runner
  ([`runner_availability.py`](../../../.github/ci/runner_availability.py)).
