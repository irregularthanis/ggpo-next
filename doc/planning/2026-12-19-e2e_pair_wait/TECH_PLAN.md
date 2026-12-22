# TECH_PLAN — E2E pairs wait 20 minutes for their partner

Status: Merged (#58, 2026-12-20)

[Product brief](PRD.md) · [Progress](PROGRESS.md)

## Contents

- [Design](#design)
- [Before and after](#before-and-after)
- [Tests](#tests)

## Design

| Artifact | Change |
| --- | --- |
| [`cross-platform-e2e.yml`](../../../.github/workflows/cross-platform-e2e.yml) `execute` | `timeout-minutes` 15 → 30; `host_agent.py --timeout` and `execute_pair.py --rendezvous-timeout` 600 → 1200, the values `execute-macos` already uses |
| [`rendezvous.py`](../../../tests/e2e/rendezvous.py) | Comment only: the 300 s rate-limit budget now sits under a 30-minute job timeout |
| [CrossPlatformTesting.md](../../architecture/CrossPlatformTesting.md) | Matrix paragraph, polling cost, failure table |

```mermaid
gantt
    dateFormat HH:mm:ss
    axisFormat %H:%M
    section android-android (10 min)
    role 1 waits, gives up :a1, 21:56:20, 10m
    role 2 waits, gives up :a2, 22:07:38, 10m
    section With 20 min
    role 1 waits :b1, 21:56:20, 20m
    role 2 starts, pair meets :milestone, 22:07:38, 0m
```

## Before and after

```yaml
# before (execute)
    timeout-minutes: 15
            --session-id "${{ matrix.scenario }}" --timeout 600
            --rendezvous-timeout 600 \

# after (execute, now the same as execute-macos)
    timeout-minutes: 30
            --session-id "${{ matrix.scenario }}" --timeout 1200
            --rendezvous-timeout 1200 \
```

## Tests

`test_both_matrices_wait_twenty_minutes_within_the_job_timeout` in
[`test_e2e_matrix.py`](../../../.github/ci/tests/test_e2e_matrix.py): in both
matrix jobs, the host agent and the rendezvous wait 1200 s, and the job
timeout leaves at least 10 minutes beyond it. It fails against the previous
workflow (`600 != 1200`).
