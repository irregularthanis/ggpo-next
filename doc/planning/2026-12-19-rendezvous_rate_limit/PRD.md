# PRD — E2E rendezvous within the API rate limit

Status: Merged (#56, 2026-12-19)

[Technical plan](TECH_PLAN.md) · [Progress](PROGRESS.md)

## Contents

- [Motivation](#motivation)
- [Outcomes](#outcomes)
- [Out of scope](#out-of-scope)

## Motivation

| Evidence | What it shows |
| --- | --- |
| Job 155899996040, `smoke / android-android / role 2`, run 50522074877 (#45) | `GET /deployments` answered `403 API rate limit exceeded for installation` at 18:48 UTC; the role failed at once |
| [`rendezvous.py` `discover()`](../../../tests/e2e/rendezvous.py) before this change | Polled every 2 s for up to 10 min: up to 300 calls per waiting role |
| Queue on 2026-12-19 | About 8 E2E runs at once (one per stack PR), partners minutes apart while waiting for runners |

The workflow token's limit (about 1,000 calls an hour) is shared by every job
in the repository, so a dozen waiting roles spent it in minutes and every
other E2E job then failed the same way.

## Outcomes

- A role waiting for its partner spends about 40 calls in ten minutes, not 300.
- A rate-limited request waits for the reset and tries again, instead of
  failing the role.
- The waiting is bounded, so a role still fails, and cleans up, within its
  job timeout when the reset is too far away.
- The macOS missing-runner check ([`runner_availability.py`](../../../.github/ci/runner_availability.py))
  reads the API the same way, so "Complete macOS compatibility" and "Complete
  native E2E matrix" do not fail because the limit ran out. It makes only a
  few calls, but it runs when the queue is congested.

## Out of scope

- Moving the rendezvous off GitHub Deployments.
- The fork owner approval check: it calls the API only on PRs from other
  authors, once per PR event.
- Reducing how many E2E runs a stack of PRs starts.
