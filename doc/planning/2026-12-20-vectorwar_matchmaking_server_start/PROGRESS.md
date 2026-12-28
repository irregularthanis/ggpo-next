# PROGRESS — Loopback tests start the matchmaking server reliably

Status: Merged (#63, 2026-12-20); open: M0-T05

[Product brief](PRD.md) · [Technical plan](TECH_PLAN.md)

## Contents

- [Milestones](#milestones)
- [Evidence ledger](#evidence-ledger)

## Milestones

- [x] M0-T01: [`matchmaking_server.py`](../../../tests/vectorwar/matchmaking_server.py)
  reserves ports, waits for the server, restarts it, reports its output.
- [x] M0-T02: Both loopback tests use it.
- [x] M0-T03: [`test_matchmaking_server.py`](../../../tests/vectorwar/test_matchmaking_server.py)
  registered as `vectorwar_matchmaking_server_start`.
- [x] M0-T04: [Matchmaking: Testing](../../architecture/Matchmaking.md#testing),
  [Testing](../../architecture/Testing.md) and [Vector War](../../architecture/VectorWar.md) updated.
- [ ] M0-T05: Green on the Linux, Windows, MinGW and macOS lanes: Linux,
  Windows and MinGW green on `master`; macOS open, its tests have never had a
  runner there.

## Evidence ledger

| Milestone | Command | Platform | Result |
| --- | --- | --- | --- |
| M0 | `python3 -m unittest discover -s tests/vectorwar -p test_matchmaking_server.py` | Linux | 6 tests pass; with a relay port held, attempt 1 of the real server exits and attempt 2 listens |
| M0 | `ctest -R 'vectorwar_matchmaking_server_start\|vectorwar_matchmaking_loopback\|vectorwar_net_proxy_loopback' --repeat until-fail:3 -j2` | Linux | 3/3 pass on every repetition |
| M0 | `ctest -j2` | Linux | 40/40 pass |
| M0-T05 | `master` at `e7cb788`: [Linux](https://github.com/irregularthanis/ggpo-next/actions/runs/51234705021), [Windows](https://github.com/irregularthanis/ggpo-next/actions/runs/51234705084), [MinGW](https://github.com/irregularthanis/ggpo-next/actions/runs/51234705037), [macOS](https://github.com/irregularthanis/ggpo-next/actions/runs/51234704975) | GitHub | Linux, Windows and MinGW pass; macOS got no runner (excused), so its tests did not run |
