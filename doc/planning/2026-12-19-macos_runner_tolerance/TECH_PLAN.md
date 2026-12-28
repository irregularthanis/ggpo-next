# TECH_PLAN — Tolerate missing macOS runners

Status: Merged (#54, 2026-12-19)

[Product brief](PRD.md) · [Progress](PROGRESS.md)

## Contents

- [Verified baseline](#verified-baseline)
- [Design](#design)
- [Tests](#tests)
- [Decisions](#decisions)

## Verified baseline

What the jobs API returns, from runs 50094090468 and 50094106030 (#50):

| Job | `conclusion` | `runner_id` | Steps | Annotation |
| --- | --- | --- | --- | --- |
| 154447931610 `macOS universal build` | `cancelled` | 0 | 0 | "The job was not acquired by Runner of type hosted even after multiple attempts" |
| 154449097299 `macos / vectorwar / vectorwar-android-macos / role 2` | `cancelled` | 0 | 0 | same |
| 154449089874 `macos / smoke / linux-macos / role 1` (Ubuntu partner of an unacquired role 2) | `failure` | set | 17 | "Process completed with exit code 1" after a 20 min wait |
| 154449090364 `macos / smoke / macos-linux / role 1` | `failure` | set | 17 | Rendezvous API HTTP 500: a real failure, still not excused |

## Design

| Artifact | Change |
| --- | --- |
| [`runner_availability.py`](../../../.github/ci/runner_availability.py) | `assess(jobs, scope)` decides; `fetch_jobs` reads the run's jobs and annotations |
| [`macos-compatibility.yml`](../../../.github/workflows/macos-compatibility.yml) | `final-report` calls it when the build or a test lane did not succeed |
| [`cross-platform-e2e.yml`](../../../.github/workflows/cross-platform-e2e.yml) | `final-report` calls it for the macOS build and pairs, and passes the excused pairs to the manifest |
| [`validate_manifest.py`](../../../tests/e2e/validate_manifest.py) | `--excused` lets listed macOS pairs be missing; records them as `excused_no_macos_runner` |
| [`affected_areas.py`](../../../.github/ci/affected_areas.py) | The script routes to `macos` and `e2e` |

```mermaid
flowchart TD
    Lane{"macOS lanes<br/>all succeeded?"} -->|yes| Pass(["Pass"])
    Lane -->|no| Script["assess()"]
    Script --> Q{"Each failure: never acquired,<br/>skipped because of one,<br/>or the partner of one?"}
    Q -->|yes| Warn(["Pass + warning"])
    Q -->|no| Fail(["Fail"])
```

The macOS aggregate before and after:

```bash
# before: any unsuccessful lane fails the check
test "$BUILD" = success
test "$TEST" = success

# after: only a missing macOS runner is excused
if test "$BUILD" = success && test "$TEST" = success; then
  exit 0
fi
python3 .github/ci/runner_availability.py --scope macos \
  --exclude "Complete macOS compatibility" --exclude "changes / classify"
```

The E2E aggregate before and after:

```bash
# before
test "$BUILD_MACOS" = success
test "$EXECUTE_MACOS" = success
python3 tests/e2e/validate_manifest.py evidence --out manifest.json

# after: non-macOS lines unchanged
if test "$BUILD_MACOS" != success || test "$EXECUTE_MACOS" != success; then
  python3 .github/ci/runner_availability.py --scope e2e \
    --pairs-out excused-macos-pairs.txt
fi
python3 tests/e2e/validate_manifest.py evidence --out manifest.json \
  --excused excused-macos-pairs.txt
```

## Tests

| Test | Cases |
| --- | --- |
| [`test_runner_availability.py`](../../../.github/ci/tests/test_runner_availability.py) | Recorded job shapes: build without runner, one test runner missing, a lane that ran and failed, a job cancelled by a person, a non-macOS shortage, an E2E partner, a pair that ran and failed, a macOS build without runner, an unrelated pair failure; both workflows call the script with `actions: read` and `checks: read` |
| [`test_orchestration.py`](../../../tests/e2e/test_orchestration.py) | The manifest accepts a missing excused macOS pair and rejects excusing a non-macOS pair |
| [`test_affected_areas.py`](../../../.github/ci/tests/test_affected_areas.py) | The script routes to `macos` and `e2e` |

## Decisions

| ID | Decision | Choice |
| --- | --- | --- |
| T1 | What counts as "no runner" | All of: `cancelled` or `failure`, no `runner_id`, no steps, a `macos-*` label, and the "not acquired" annotation. A job cancelled by a person has no such annotation and still fails |
| T2 | E2E partners | The other role of a pair whose macOS role was never acquired is excused, whether it failed or timed out waiting |
