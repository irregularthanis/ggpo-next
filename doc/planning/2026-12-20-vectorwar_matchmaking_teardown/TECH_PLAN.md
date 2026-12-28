# TECH_PLAN — Matchmaking loopback players leave together

Status: Merged (#61, 2026-12-20)

[Product brief](PRD.md) · [Progress](PROGRESS.md)

## Contents

- [Verified baseline](#verified-baseline)
- [Design](#design)
- [Before and after](#before-and-after)
- [Tests](#tests)
- [Decisions](#decisions)

## Verified baseline

| Fact | Where |
| --- | --- |
| Paths fall back on 500 ms of silence, or when direct RTT exceeds relay RTT by 20 ms | [`vw_path_selector.cpp`](../../../src/apps/vectorwar/net/vw_path_selector.cpp) `PathConfig`, lines 144–154 |
| The path proxy runs on its own thread, so pausing the main loop does not stall it | [`vw_path_proxy.cpp:57`](../../../src/apps/vectorwar/net/vw_path_proxy.cpp) |
| Without a barrier, a finished player waits up to 5 s for *its own* paths to settle, then exits | [`headless_main.cpp`](../../../src/apps/vectorwar/headless_main.cpp) |
| The test ran players without the barrier | [`run_matchmaking_loopback.py`](../../../tests/vectorwar/run_matchmaking_loopback.py) |
| No other caller combines `--matchmaking` with the barrier (public game, NAT matrix: no barrier; E2E: barrier, direct sessions) | `git grep` of `tests/` and `.github/workflows/` |

## Design

| Artifact | Change |
| --- | --- |
| [`headless_main.cpp`](../../../src/apps/vectorwar/headless_main.cpp) | Under the barrier, the ready file exists only while `MatchmadePathsSettled` (always after 10 s); removed otherwise. `MatchmadePathsSettled(NULL)` is true, so direct sessions are unchanged |
| [`run_matchmaking_loopback.py`](../../../tests/vectorwar/run_matchmaking_loopback.py) | Every player gets the barrier; the harness finalizes once all ready files exist at once; output goes to files (players now outlive the polling); new stall round: SIGSTOP one of 3 players for 1.5 s once all are ready, wait a second, then wait for all ready again |
| [Matchmaking.md](../../architecture/Matchmaking.md), [VectorWar.md](../../architecture/VectorWar.md), [Testing.md](../../architecture/Testing.md) | The barrier's matchmade meaning, the stall round |

```mermaid
sequenceDiagram
    participant H as Harness
    participant P1 as Player 1
    participant P3 as Player 3
    P1->>H: ready (settled)
    P3->>H: ready (settled)
    H->>P3: SIGSTOP 1.5 s, SIGCONT
    Note over P1,P3: paths to P3 fall back
    P1--xH: ready removed
    P1->>P3: probes (both still running)
    Note over P1,P3: direct again
    P1->>H: ready
    H->>P1: finalize (all ready)
    H->>P3: finalize
```

## Before and after

```cpp
// before: ready as soon as the barrier starts
while (!MarkerExists(finalize_path)) {
   VectorWar_Idle(1);
   if (!WriteState(ready_path, ...)) return 1;
   ...

// after: ready only while this player's paths are settled
while (!MarkerExists(finalize_path)) {
   VectorWar_Idle(1);
   if (MatchmadePathsSettled(matchmade) || host->NowMs() - barrier_start > 10000) {
      if (!WriteState(ready_path, ...)) return 1;
   } else {
      remove(ready_path);
   }
   ...
```

## Tests

| Check | Result |
| --- | --- |
| Stall round with the new harness and `master`'s `headless_main.cpp` | Fails 3/3: `(1, 3, relay), (2, 3, relay)` twice, `(2, 3, relay)` once |
| Stall round with this change | Players 1 and 2 fall back once on their link to 3 and switch back (`switches=2 fallbacks=1`); every pair direct |
| `ctest -R vectorwar_matchmaking_loopback --repeat until-fail:5` | 5/5 pass, 13–15 s each |
| Full local `ctest -j2` | 39/39 pass |

An earlier attempt stalled only the main loop (a `VW_HEADLESS_STALL_MS`
sleep) and caused no fallback even at 3 s, because the path thread kept
running; it was dropped for SIGSTOP.

## Decisions

| ID | Decision | Choice |
| --- | --- | --- |
| T1 | Coordination | The existing completion barrier, not a new mechanism; the ready file gains a meaning only in matchmade sessions |
| T2 | Give-up bound | Ready after 10 s regardless, inside the barrier's 15 s timeout, so a path that never recovers still fails the route check rather than a timeout |
| T3 | Windows | The stall round needs SIGSTOP; it prints `SKIP stall recovery` there |
