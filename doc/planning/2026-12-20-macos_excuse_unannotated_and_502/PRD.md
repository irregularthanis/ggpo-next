# PRD — macOS excuse: unannotated cancellations and 502 job lists

Status: Merged (#68, 2026-12-20); follow-up #70 merged 2026-12-21; #71 closed unmerged

[Technical plan](TECH_PLAN.md) · [Progress](PROGRESS.md)

## Contents

- [Motivation](#motivation)
- [Outcomes](#outcomes)
- [Out of scope](#out-of-scope)

## Motivation

On #48, "Complete native E2E matrix" failed (run 50642617324) although its only
problem was missing macOS runners, which `runner_availability.py` (#54) is
meant to excuse. Two separate gaps:

| Gap | Evidence |
| --- | --- |
| The jobs list answered **502** at 100 per page, on every try, and the script exited with a traceback | Aggregate job 156282033022; the same request still failed an hour later, while 50 and 30 per page worked (79 jobs); #58's run worked at 100 |
| Two macOS roles were cancelled by GitHub with **no annotation** (no runner, no steps, 0 annotations), so even a working API would not excuse them; their Linux partners failed after the 20-minute wait | Jobs 156275236262 (`linux-macos` role 2), 156275235913 (`macos-linux` role 1); in the same minutes the macOS universal build of another run got the "not acquired" annotation |

## Outcomes

- A 5xx at one page size does not fail the check: the jobs are listed again
  with smaller pages.
- A macOS job that GitHub cancelled with no runner and no steps counts as
  "no runner" even without the annotation, as long as the run itself was not
  cancelled (a person cancels the whole run).
- When the macOS build never got a runner, the native E2E check excuses
  every macOS pair, although GitHub then reports the pair matrix as one
  unexpanded skipped job (follow-up, run 50865024688 on #43).
- Unchanged: a job that got a runner and failed or was cancelled still fails;
  a job without a runner that *failed* (not cancelled) still needs the
  annotation; non-macOS shortages still fail.

## Out of scope

- Runner shortages themselves.
- Other platforms.
