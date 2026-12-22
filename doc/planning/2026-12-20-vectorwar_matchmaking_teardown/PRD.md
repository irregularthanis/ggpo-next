# PRD — Matchmaking loopback players leave together

Status: Merged (#61, 2026-12-20)

[Technical plan](TECH_PLAN.md) · [Progress](PROGRESS.md)

## Contents

- [Motivation](#motivation)
- [Outcomes](#outcomes)
- [Out of scope](#out-of-scope)

## Motivation

Job 156010468842 (`macOS tests (macos-15)`, master run 50560655318) failed
`vectorwar_matchmaking_loopback` in its 4-player round:

| Player | Routes reported | Fallbacks |
| --- | --- | --- |
| 1, 2, 4 | Direct to everyone, player 3 included | 0 |
| 3 | Relay to 1, 2 and 4 | 1 on each |

All four reached frame 180 with checksum `f23584de`; the test failed on
"expected every pair on direct". Player 3's three direct paths fell back at
once while its peers saw nothing wrong: a hiccup in player 3's process on a
loaded VM. Its peers were settled, so they left after their fixed wait, and
with nobody answering its probes player 3 could not get back to direct.

The same test failed this way on macos-26 (#59) and macos-26-intel (#48).

## Outcomes

- No player leaves while another is still recovering its paths.
- A deliberate stall (one player frozen for 1.5 s) recovers to direct on every pair.
- Direct (non-matchmade) sessions under the barrier behave as before.

## Out of scope

- The fallback thresholds themselves (500 ms silence, 20 ms RTT margin).
- The other macOS loopback failures (`peer_loopback`, `close-notice`); see
  the [macOS network diagnostics](../2026-12-19-macos_network_diagnostics/PRD.md).
