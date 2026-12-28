# PRD — Diagnose the intermittent macOS loopback failures

Status: Merged (#59, 2026-12-20)

[Technical plan](TECH_PLAN.md) · [Progress](PROGRESS.md)

## Contents

- [Motivation](#motivation)
- [Outcomes](#outcomes)
- [Out of scope](#out-of-scope)

## Motivation

About 5 of some 80 macOS test jobs on 2026-12-19 failed in loopback network
tests, each of which passes in other runs:

| Job | Runner | Test | Symptom |
| --- | --- | --- | --- |
| 155947594778 (#45) | macos-15 | `macos_embedder_close-notice` | The observer never reported the disconnect in 20 s |
| 155976733890 (#58) | macos-26 | `macos_peer_loopback` | "timed out waiting for GGPO running event" after 15 s |
| 155837045306 (#48) | macos-26 | `macos_peer_loopback` | |
| 155826894606 (#48) | macos-26-intel | `vectorwar_matchmaking_loopback` | |
| 155837045206 (#48) | macos-26-intel | (no summary in the log) | |

The logs hold one line each, so the cause cannot be told apart from guesses.
The leading one: the harness reserves a UDP port, releases it, and the peer
binds it a moment later, while CTest runs three tests at once.

## Outcomes

- A manual workflow that reproduces the failures often enough to study.
- For every failing iteration: what each peer bound, sent and received, and
  which process held which UDP port at the time.
- A comparison of one test at a time against three at a time.

## Out of scope

- The fix: it follows from what the evidence shows.
- Linux, Windows and Android, where these failures were not seen.
