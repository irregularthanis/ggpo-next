# TECH_PLAN — macOS excuse: unannotated cancellations and 502 job lists

Status: Merged (#68, 2026-12-20); follow-up #70 merged 2026-12-21; #71 closed unmerged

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
| [`runner_availability.py`](../../../.github/ci/runner_availability.py), follow-up | `assess(..., "e2e")`: when "Build native macOS peer" was never acquired and no expanded `macos / <fixture> / <scenario> / role N` job exists, the excused pairs are `E2E_MACOS_PAIRS`, built from `validate_manifest.MACOS_SCENARIOS` |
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

Follow-up, before and after (`assess`, e2e scope):

```python
# before: pairs come only from expanded job names, so an unexpanded matrix
# ("macos / ${{ matrix.fixture }} / ...") excuses no pair
build_unavailable = "Build native macOS peer" in unavailable or (
    scope == "macos" and bool(unavailable))

# after
build_unavailable = "Build native macOS peer" in unavailable or (
    scope == "macos" and bool(unavailable))
if (scope == "e2e" and "Build native macOS peer" in unavailable
        and not any(E2E_MACOS_JOB.match(j["name"]) for j in jobs)):
    pairs |= E2E_MACOS_PAIRS
```

```mermaid
flowchart TD
    B{"macOS build<br/>never acquired?"} -->|no| N["pairs from<br/>job names"]
    B -->|yes| X{"expanded<br/>macos / ... jobs?"}
    X -->|yes| N
    X -->|"no (one template job)"| All["every macOS pair<br/>(E2E_MACOS_PAIRS)"]
    N --> M["validate_manifest<br/>--excused"]
    All --> M
```

## Tests

| Test | Cases |
| --- | --- |
| [`test_runner_availability.py`](../../../.github/ci/tests/test_runner_availability.py) | New, from run 50642617324: excused when the run was not cancelled, still failing when it was, strict by default; an unannotated *failure* and a non-macOS job are not excused; macOS scope build without runner. Pages: 100 failing falls back to 50; every size failing raises; a working API stays at 100. `main`: only `RUN_CANCELLED=false` relaxes; both aggregates pass `job.status == 'cancelled'`. Existing cases unchanged |
| [`test_runner_availability.py`](../../../.github/ci/tests/test_runner_availability.py), follow-up | New, from run 50865024688: the build without a runner and one unexpanded skipped pair job excuse all 14 macOS pairs; those pairs make `validate_manifest.build_manifest` pass with every other report present; a build that got a runner and failed or was cancelled still fails, with no pair excused. The existing expanded-matrix case is unchanged |
| [`test_workflow_expressions.py`](../../../.github/ci/tests/test_workflow_expressions.py) | New: no workflow calls a status function outside `if:` (inline and folded `if:` allowed, comments ignored; flags line 179 of the first push's `macos-compatibility.yml`) |

## Decisions

| ID | Decision | Choice |
| --- | --- | --- |
| T1 | Unannotated cancellations | Excused only while the run is not cancelled (owner's choice) |
| T2 | Default | Strict when `RUN_CANCELLED` is missing or anything but `false` |
| T3 | Page sizes | 100, then 50, then 25, only after the transport's own 5xx retries |
| T4 | Run state in `env` | `job.status == 'cancelled'`, since `cancelled()` is rejected there |
| T5 | Unbuilt macOS peer (follow-up) | Every macOS pair is excused only when no expanded pair job exists; an expanded matrix keeps the per-job rule, so the existing case keeps its exact pairs |
