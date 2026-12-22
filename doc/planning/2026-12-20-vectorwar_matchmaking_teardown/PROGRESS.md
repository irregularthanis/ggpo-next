# PROGRESS — Matchmaking loopback players leave together

Status: Merged (#61, 2026-12-20); open: M0-T04

[Product brief](PRD.md) · [Technical plan](TECH_PLAN.md)

## Contents

- [Milestones](#milestones)
- [Evidence ledger](#evidence-ledger)

## Milestones

- [x] M0-T01: Ready only while settled, in matchmade sessions.
- [x] M0-T02: The loopback test uses the barrier; stall round.
- [x] M0-T03: Matchmaking.md, VectorWar.md, Testing.md.
- [ ] M0-T04: Passes on the macOS, Linux and Windows lanes.

## Evidence ledger

| Milestone | Command | Platform | Result |
| --- | --- | --- | --- |
| M0 | Stall round, `master` headless | Linux | Fails 3/3 (players left on relay) |
| M0 | `ctest -R vectorwar_matchmaking_loopback --repeat until-fail:5` | Linux | 5/5 pass |
| M0 | `ctest -j2` (Release, Vector War on, built with `-j2`) | Linux | 39/39 pass |
