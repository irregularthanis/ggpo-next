# TECH_PLAN — macOS excuse: unannotated cancellations and 502 job lists

Status: In review

[Product brief](PRD.md) · [Progress](PROGRESS.md)

## Contents

- [Verified baseline](#verified-baseline)
- [Design](#design)
- [Before and after](#before-and-after)
- [Tests](#tests)
- [Decisions](#decisions)

## Verified baseline

| Fact | Where |
| --- | --- |
| `GET /actions/runs/50642617324/jobs?filter=latest&per_page=100` answers 502 repeatedly; `per_page=50` and `30` answer 79 jobs | `gh api`, 2026-12-20 |
| The two macOS roles: `conclusion` cancelled, `runner_id` null, 0 steps, 0 annotations, `completed_at` before `started_at` | jobs API and check-runs API |
| `never_acquired` required the annotation | [`runner_availability.py`](../../../.github/ci/runner_availability.py) |
| Status functions (`cancelled()`, `always()`, …) are accepted only in `if:`; in a step's `env` they make the whole workflow file invalid, so it runs no jobs and its required check never reports (first push of this pull request) | GitHub Actions expressions |
| `job.status` is allowed in `env` and reads `cancelled` once the run is cancelled | GitHub Actions `job` context |
| `tested_merge.py` lists jobs the same way | [`tested_merge.py`](../../../.github/ci/tested_merge.py) `_jobs` |

## Design

| Artifact | Change |
| --- | --- |
| [`runner_availability.py`](../../../.github/ci/runner_availability.py) | `list_jobs(transport, run_id, page_sizes=(100, 50, 25))`: on a 5xx after the transport's retries, list again with the next size. `never_acquired(job, run_cancelled=True)` and `assess(..., run_cancelled=True)`: with `run_cancelled=False`, a cancelled macOS job with no runner and no steps counts without the annotation. `main` reads `RUN_CANCELLED` (only `false` relaxes) |
| `macos-compatibility.yml`, `cross-platform-e2e.yml` | The aggregate step passes `RUN_CANCELLED: ${{ job.status == 'cancelled' }}` |
| [`tested_merge.py`](../../../.github/ci/tested_merge.py) | `_jobs` uses `list_jobs` |

```mermaid
flowchart TD
    Job["macOS job, not success"] --> R{"runner or steps?"}
    R -->|yes| Genuine(["genuine failure"])
    R -->|no| A{"'not acquired'<br/>annotation?"}
    A -->|yes| Excused(["no runner: excused"])
    A -->|no| C{"cancelled, and the run<br/>not cancelled?"}
    C -->|yes| Excused
    C -->|no| Genuine
```

## Before and after

```python
# before
def never_acquired(job):
    return (job.get("conclusion") in ("cancelled", "failure")
            and not job.get("runner_id") and not job.get("steps")
            and any(label.startswith("macos") for label in job.get("labels", ()))
            and any(NOT_ACQUIRED in message for message in job.get("annotations", ())))

# after
def never_acquired(job, run_cancelled=True):
    if not (job.get("conclusion") in ("cancelled", "failure")
            and not job.get("runner_id") and not job.get("steps")
            and any(label.startswith("macos") for label in job.get("labels", ()))):
        return False
    if any(NOT_ACQUIRED in message for message in job.get("annotations", ())):
        return True
    return not run_cancelled and job.get("conclusion") == "cancelled"
```

## Tests

| Test | Cases |
| --- | --- |
| [`test_runner_availability.py`](../../../.github/ci/tests/test_runner_availability.py) | New, from run 50642617324: excused when the run was not cancelled, still failing when it was, strict by default; an unannotated *failure* and a non-macOS job are not excused; macOS scope build without runner. Pages: 100 failing falls back to 50; every size failing raises; a working API stays at 100. `main`: only `RUN_CANCELLED=false` relaxes; both aggregates pass `job.status == 'cancelled'`. Existing cases unchanged |
| [`test_workflow_expressions.py`](../../../.github/ci/tests/test_workflow_expressions.py) | New: no workflow calls a status function outside `if:` (inline and folded `if:` allowed, comments ignored; flags line 179 of the first push's `macos-compatibility.yml`) |

## Decisions

| ID | Decision | Choice |
| --- | --- | --- |
| T1 | Unannotated cancellations | Excused only while the run is not cancelled (owner's choice) |
| T2 | Default | Strict when `RUN_CANCELLED` is missing or anything but `false` |
| T3 | Page sizes | 100, then 50, then 25, only after the transport's own 5xx retries |
| T4 | Run state in `env` | `job.status == 'cancelled'`, since `cancelled()` is rejected there |
