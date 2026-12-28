# TECH_PLAN — Evidence from the embedder contracts

Status: Merged (#45, 2026-12-20)

[Product brief](PRD.md) · [Progress](PROGRESS.md)

## Contents

- [Design](#design)
- [Before and after](#before-and-after)
- [Tests](#tests)
- [Decisions](#decisions)

## Design

| Artifact | Change |
| --- | --- |
| [`embedder_contracts.py`](../../../tests/smoke/embedder_contracts.py) | `EVIDENCE` list; `run_captured` and the SyncTest contract append what each run printed and wrote; `main` prints it when the outcome is not the expected one |
| [`test_embedder_contracts.py`](../../../tests/smoke/test_embedder_contracts.py) | New, registered as `embedder_contract_harness` in [`tests/CMakeLists.txt`](../../../tests/CMakeLists.txt) |
| [Testing.md: Embedder contracts](../../architecture/Testing.md#embedder-contracts) | The evidence, with an example, and the new test row |

```mermaid
flowchart LR
    Run["run_captured /<br/>SyncTest run"] --> Ev["EVIDENCE += output,<br/>results, error"]
    Ev --> Out{"observed ==<br/>expected?"}
    Out -->|yes| One(["One summary line"])
    Out -->|no| All(["Summary line +<br/>all evidence"])
```

## Before and after

```text
# before
embedder-contract close-notice: unexpected: the observer never reported the disconnect (expected master-failure)

# after
embedder-contract close-notice: unexpected: the observer never reported the disconnect (expected master-failure)
--- peer pair, 180 frames ---
peer-smoke: player=1 ...
peer-smoke: player=2 ...
results: [{"closed_at_ms": ..., ...}, {"disconnect_seen": false, "unexpected_disconnects": ..., ...}]
error: none
```

## Tests

| Case | Expected |
| --- | --- |
| Observer never reports the disconnect (the 2026-12-19 failure) | Exit 1; peer output and both result JSONs printed |
| `master-failure` seen, as expected | Exit 0; no evidence printed |
| `pass` seen where `master-failure` was expected | Exit 1; evidence printed |
| A peer pair fails | The peer's output and the error printed, `results: null` |
| SyncTest without its summary line | The fixture's output printed |

All five fail against the previous harness.

## Decisions

| ID | Decision | Choice |
| --- | --- | --- |
| T1 | Where to collect evidence | One module-level list filled by the shared runners, not a third return value: the contracts added by M1–M4 keep their `(outcome, detail)` shape, so the change carries up the stack without edits |
| T2 | When to print | Whenever `observed != expected`, including an unexpected `pass`, so a surprise fix is explainable too |
