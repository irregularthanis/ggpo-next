# PRD — Loopback tests start the matchmaking server reliably

Status: Merged (#63, 2026-12-20)

[Technical plan](TECH_PLAN.md) · [Progress](PROGRESS.md)

## Contents

- [Motivation](#motivation)
- [Outcomes](#outcomes)
- [Out of scope](#out-of-scope)

## Motivation

On #58, `vectorwar_matchmaking_loopback` failed on macOS Intel (job
156084241181): the 2-player round passed, then all 3 players of the next round
failed with `matchmaking server unreachable` within 8.9 s. That error means no
answer from the lobby within the player's 5 s limit.

The test, and `vectorwar_net_proxy_loopback` likewise, started the server
unsafely:

| Weakness | Effect |
| --- | --- |
| The relay range started at the lowest of several random free ports and ran upward; the ports after the first were never checked | Another test running alongside (`ctest --parallel 3`) may hold one; the server then exits at startup (reproduced: it does exit) |
| A fixed 0.5 s sleep instead of waiting for the server | On a slow runner players may ask before it listens |
| Server output in a pipe that nobody read | The failure gave no reason |

## Outcomes

- No player starts until the server has bound its lobby and every relay port.
- A port taken between the check and the server's bind costs a restart, not a
  failed test.
- When the server cannot start, or a session fails, the test prints the
  server's own output.

## Out of scope

- The matchmaking server and Vector War themselves (unchanged).
- The NAT matrix, which runs its server inside network namespaces.
