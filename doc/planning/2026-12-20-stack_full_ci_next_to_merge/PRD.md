# PRD — Full CI only for the stacked pull request next to merge

Status: Merged (#64, 2026-12-20)

[Technical plan](TECH_PLAN.md) · [Progress](PROGRESS.md)

## Contents

- [Motivation](#motivation)
- [Outcomes](#outcomes)
- [Out of scope](#out-of-scope)

## Motivation

The embedder-support stack (#45, #47–#52) is a `gh stack`: #45 is based on
`master`, each other pull request on the branch below it. Every merge to
`master` makes stack sync rebase all seven branches, and every pull request
re-ran every workflow.

| Measure | Value |
| --- | --- |
| Stack syncs from 2026-12-19 14:56 to 2026-12-20 06:00 | 7 (heads of #45: `b84a1a2` … `c7a44b8`) |
| Pull-request runs per stack PR in that time | 51–62, about a third cancelled by the next sync |
| Jobs started by the 06:00 sync alone | about 400, about 70 of them on macOS (5 macOS runners) |

Only the bottom pull request can merge next; the others are rebased and
tested again after each lower merge. The macOS load also split E2E pairs on
other pull requests (#58, #61, #63).

## Outcomes

- A pull request based on `master` gets full CI, as before.
- A stacked pull request gets only the cheap checks; its aggregate checks
  still report, and the classifier says why.
- When the pull request below merges, the next one gets full CI even before
  GitHub retargets it.
- The `ci-full` label plus a re-run tests any stacked pull request fully.
- Any doubt tests everything.

## Out of scope

- Stack sync itself, and how stacks are merged.
- `master` pushes, manual and scheduled runs.
- The E2E matrix, which already starts only for pull requests based on `master`.
