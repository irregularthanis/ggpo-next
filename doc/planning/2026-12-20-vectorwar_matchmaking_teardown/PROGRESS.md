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
- [ ] M0-T04: Passes on the macOS, Linux and Windows lanes: Linux and Windows
  green on `master`; macOS open, its tests have never had a runner there.

## Evidence ledger

| Milestone | Command | Platform | Result |
| --- | --- | --- | --- |
| M0 | Stall round, `master` headless | Linux | Fails 3/3 (players left on relay) |
| M0 | `ctest -R vectorwar_matchmaking_loopback --repeat until-fail:5` | Linux | 5/5 pass |
| M0 | `ctest -j2` (Release, Vector War on, built with `-j2`) | Linux | 39/39 pass |
| M0-T04 | `master` at `e7cb788`: [Linux](https://github.com/irregularthanis/ggpo-next/actions/runs/51234705021), [Windows](https://github.com/irregularthanis/ggpo-next/actions/runs/51234705084), [macOS](https://github.com/irregularthanis/ggpo-next/actions/runs/51234704975) | GitHub | Linux and Windows pass; macOS got no runner (excused), so its tests did not run |
