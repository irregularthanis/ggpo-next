# PRD — Tolerate missing macOS runners

Status: Merged (#54, 2026-12-19)

[Technical plan](TECH_PLAN.md) · [Progress](PROGRESS.md)

## Contents

- [Motivation](#motivation)
- [Outcomes](#outcomes)
- [Out of scope](#out-of-scope)

## Motivation

The free macOS runners are often unavailable, so the two required macOS
checks failed on pull requests whose code was fine:

| Pull request | Required check | Cause | Evidence |
| --- | --- | --- | --- |
| #50 | Complete macOS compatibility | `macOS universal build` never got a runner | job 154447931610: cancelled, `runner_id` 0, no steps, "not acquired" annotation |
| #50 | Complete native E2E matrix | The macOS roles of `smoke / linux-macos` and `vectorwar-android-macos` never got a runner; their Linux partners failed waiting | jobs 154449097299 (no runner), 154449089874 (partner) |
| #53 | All "Complete" checks | Runner queue stalled for over an hour; runs cancelled by hand | runs 50507478838 (macOS), 50507478863 (E2E) |

## Outcomes

- A macOS job that GitHub never gave a runner no longer fails "Complete macOS
  compatibility" or "Complete native E2E matrix", and neither do the jobs that
  fail or skip only because of it.
- Every other failure still fails, macOS included.
- A run that passes this way says so: a "macOS not qualified" warning, and
  the excused E2E pairs in the manifest.

## Out of scope

- Runner shortages on other platforms (they still fail).
- Self-hosted or paid macOS runners.
