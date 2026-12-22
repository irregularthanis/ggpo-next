# PRD — Evidence from the embedder contracts

Status: Merged (#45, 2026-12-20)

[Technical plan](TECH_PLAN.md) · [Progress](PROGRESS.md)

## Contents

- [Motivation](#motivation)
- [Outcomes](#outcomes)
- [Out of scope](#out-of-scope)

## Motivation

| Evidence | What it shows |
| --- | --- |
| Job 155947594778, `macOS tests (macos-15)`, run 50540577202 (#45) | `macos_embedder_close-notice`: "unexpected: the observer never reported the disconnect (expected master-failure)" after 21.3 s, and nothing else |
| The same test in 14 other macos-15 runs on the stack | Passed |
| [`embedder_contracts.py`](../../../tests/smoke/embedder_contracts.py) before this change | Captures both peers' output and result JSON, then discards them |

With one line of output, an intermittent failure cannot be diagnosed.

## Outcomes

- A contract whose outcome differs from the expected one prints both peers'
  output, their result JSON, and the error.
- A run that ends as expected prints the same single line as before.
- Contracts added by later milestones get this without changes.

## Out of scope

- The cause of the macOS failure itself; this change makes the next one
  explainable.
- Running network tests serially.
