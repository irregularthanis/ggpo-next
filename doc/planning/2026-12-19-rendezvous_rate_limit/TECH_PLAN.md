# TECH_PLAN — E2E rendezvous within the API rate limit

Status: Merged (#56, 2026-12-19)

[Product brief](PRD.md) · [Progress](PROGRESS.md)

## Contents

- [Design](#design)
- [Before and after](#before-and-after)
- [Tests](#tests)
- [Decisions](#decisions)

## Design

| Artifact | Change |
| --- | --- |
| [`rendezvous.py`](../../../tests/e2e/rendezvous.py) `discover()` | Interval starts at 2 s and grows by half up to 20 s; the last sleep stops at the deadline; each lookup passes the deadline to the transport |
| [`rendezvous.py`](../../../tests/e2e/rendezvous.py) `GitHubTransport` | Recognises a rate limit, waits for the reset and repeats the request, within a 300 s budget per transport and the caller's deadline |
| [`runner_availability.py`](../../../.github/ci/runner_availability.py) `fetch_jobs()` | Reads the jobs and annotations through `GitHubTransport` instead of its own `urlopen`, so it gets the 5xx retries and the rate-limit wait |
| [`macos-compatibility.yml`](../../../.github/workflows/macos-compatibility.yml) | The aggregate's sparse checkout adds `tests/e2e`, where the transport lives (the E2E aggregate already checks out everything) |
| [CrossPlatformTesting.md](../../architecture/CrossPlatformTesting.md) | Polling step and a failure-table row |
| [CIWorkflows.md: Missing macOS runners](../../architecture/CIWorkflows.md#missing-macos-runners) | The script waits out the rate limit; the extra checkout |
| [Testing.md](../../architecture/Testing.md) | `cross_host_rendezvous_contract` row |

```mermaid
flowchart TD
    Send["Send request"] --> Code{"403 or 429?"}
    Code -->|no| Rest["5xx retries / success / error as before"]
    Code -->|yes| Limit{"Remaining 0, Retry-After,<br/>or 'rate limit' message?"}
    Limit -->|no| Fail(["Fail: a real 403"])
    Limit -->|yes| Wait["wait = Retry-After,<br/>else reset - now + 1,<br/>else 60 s"]
    Wait --> Fits{"wait ≤ budget left<br/>and ≤ deadline left?"}
    Fits -->|yes| Sleep["Sleep, spend budget"] --> Send
    Fits -->|no| Fail2(["Fail now; cleanup runs"])
```

## Before and after

Polling:

```python
# before: 300 calls in 10 minutes
while time.monotonic() < deadline:
    matches = self._matching(self.transport.request("GET", f"/deployments?{query}"))
    ...
    time.sleep(poll_seconds)

# after: 2, 3, 4.5, 6.75, 10.1, 15.2, then 20 s; about 40 calls in 10 minutes
while clock() < deadline:
    matches = self._matching(
        self.transport.request("GET", f"/deployments?{query}", deadline=deadline))
    ...
    sleep(max(min(interval, deadline - clock()), 0))
    interval = min(interval * 1.5, max_poll_seconds)
```

The missing-runner check's API reader:

```python
# before: its own urlopen; one refusal fails the macOS check
def fetch_jobs(api, repo, run_id, token):
    data = _get(f"{api}/repos/{repo}/actions/runs/{run_id}/jobs?...", token)

# after: the shared transport retries 5xx and waits out the rate limit
def fetch_jobs(transport, run_id):
    data = transport.request("GET", f"/actions/runs/{run_id}/jobs?...")
```

A rate-limited response:

```text
before: RuntimeError: GitHub API GET /deployments?... failed: 403 {"message": "API rate limit exceeded for installation. ..."}
after:  GitHub API GET /deployments?... failed: 403 {...}; waiting 121s for the reset
        (then the same request again)
```

## Tests

New cases in [`test_rendezvous.py`](../../../tests/e2e/test_rendezvous.py), all
on an injected clock so nothing really sleeps:

| Class | Cases |
| --- | --- |
| `DiscoverBackoffTests` | Interval sequence and cap; a ten-minute wait makes 26–40 lookups; the last sleep stops at the deadline; lookups carry the deadline; a record found at once does not sleep |
| `TransportRateLimitTests` | Waits until `X-RateLimit-Reset`; creation waits too; `Retry-After` honoured; message without headers waits 60 s; a reset beyond the budget fails without waiting; waits share one budget; the caller's deadline bounds the wait; a plain 403 is not a rate limit |

In [`test_runner_availability.py`](../../../.github/ci/tests/test_runner_availability.py):

| Class | Cases |
| --- | --- |
| `FetchJobs` | Pages through jobs and reads annotations only for runner-less failed or cancelled jobs; a rate-limited lookup waits for the reset and succeeds |
| `Workflows` | The macOS aggregate checks out `tests/e2e` and `.github/ci` |

These three fail against the previous script and workflow.

The existing `FakeTransport.request` gains an ignored `deadline` parameter; no
existing assertion changes. All 13 new tests fail against the previous
`rendezvous.py`.

## Decisions

| ID | Decision | Choice |
| --- | --- | --- |
| T1 | Retry creation on a rate limit | Yes: GitHub rejects a rate-limited request before acting on it, so a pair still cannot publish twice. 5xx keeps the old rule (creation never retried) |
| T2 | Wait budget | 300 s per transport, and never past the rendezvous deadline: the role jobs time out at 15 min, so a role must fail with time left for cleanup |
| T3 | Poll cap | 20 s: a partner that arrives late connects within 20 s, against a 10-minute deadline |
