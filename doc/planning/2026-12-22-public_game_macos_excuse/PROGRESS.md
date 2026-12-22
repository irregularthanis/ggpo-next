# PROGRESS — Public game: excuse a missing macOS runner

Status: In review

[Product brief](PRD.md) · [Technical plan](TECH_PLAN.md)

## Contents

- [Milestones](#milestones)
- [Evidence ledger](#evidence-ledger)

## Milestones

### M0: Excuse (depends: none)

- [x] M0-T01: `--scope game` in [`runner_availability.py`](../../../.github/ci/runner_availability.py).
- [x] M0-T02: Both final jobs call it; permissions and checkout.
- [x] M0-T03: New cases in [`test_runner_availability.py`](../../../.github/ci/tests/test_runner_availability.py).
- [x] M0-T04: [CI workflows: Missing macOS runners](../../architecture/CIWorkflows.md#missing-macos-runners), [Testing: Public multi-platform game](../../architecture/Testing.md#public-multi-platform-game).
- [ ] M0-T05: Green on this pull request.
- [ ] M0-T06: After merge, the `master` push runs the game (Infrastructure runs on workflow changes): it passes, or is excused with the warning if macOS gets no runner.

## Evidence ledger

| Milestone | Command | Platform | Result |
| --- | --- | --- | --- |
| M0 | `python3 -m unittest discover -s .github/ci/tests` | Linux | 129 tests pass |
| M0 | The same with the excuse for other players removed | Linux | 9 of the 13 `PublicGame` cases fail |
| M0 | `assess(..., "game", run_cancelled=False)` on run 50985546439 attempt 1 (jobs and annotations from the live API) | Linux | As the game's final job: pass, the four players excused. As Infrastructure's: fails only on the game's own final job, which ran the old rule and failed |
| M0 | `actionlint` on both workflows (container `rhysd/actionlint`) | Linux | No findings |
