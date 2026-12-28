# TECH_PLAN — Shorter macOS partner waits in the native E2E matrix

Status: Merged (#77, 2026-12-22)

[Product brief](PRD.md) · [Progress](PROGRESS.md)

## Contents

- [Verified baseline](#verified-baseline)
- [Design](#design)
- [Tests](#tests)
- [Decisions](#decisions)

## Verified baseline

- Role 2 runs [`execute_pair.py`](../../../tests/e2e/execute_pair.py), whose
  `--rendezvous-timeout` bounds only the search for role 1's deployment record;
  once found, the match runs to its own deadlines (a 60 s ready wait, then
  20 s plus 20 s to collect).
- Role 1 runs [`host_agent.py`](../../../tests/e2e/host_agent.py), whose
  `--timeout` timer starts after publishing and shuts the control server down
  when it fires, connected or not. So role 1's limit has to cover the wait
  and the match.
- Before this change both were 1200 s in both matrices, checked by
  `test_both_matrices_wait_twenty_minutes_within_the_job_timeout` in
  [`test_e2e_matrix.py`](../../../.github/ci/tests/test_e2e_matrix.py).
- Both `macos-macos` pairs ran both roles on `macos-15-intel`.

## Design

Only the `execute-macos` job changes:

```yaml
# Before
python tests/e2e/host_agent.py ... --timeout 1200
python tests/e2e/execute_pair.py ... --rendezvous-timeout 1200
- {fixture: smoke, scenario: macos-macos, role: 2, platform: macos, os: macos-15-intel, ...}
- {fixture: vectorwar, scenario: vectorwar-macos-macos, role: 2, platform: macos, os: macos-15-intel, ...}

# After
python tests/e2e/host_agent.py ... --timeout 900
python tests/e2e/execute_pair.py ... --rendezvous-timeout 720
- {fixture: smoke, scenario: macos-macos, role: 2, platform: macos, os: macos-15, ...}
- {fixture: vectorwar, scenario: vectorwar-macos-macos, role: 2, platform: macos, os: macos-15, ...}
```

```mermaid
sequenceDiagram
    participant R1 as Role 1 (host agent)
    participant GH as GitHub deployment
    participant R2 as Role 2 (coordinator)
    R1->>GH: publish address (timer starts, 15 min)
    Note over R2: queued for a runner
    R2->>GH: discover (up to 12 min)
    R2->>R1: signed control commands
    Note over R1,R2: match, about 3 min at most
    R2-->>R1: collect and finalize
    Note over R1: stops at the latest 15 min after publishing
```

| Case | Before | After |
| --- | --- | --- |
| macOS half never starts, role 1 waits | 20 min | 15 min |
| macOS half never starts, role 2 waits | 20 min | 12 min |
| macOS role 2 arrives at minute 11 | plays | plays (role 1 has 4 min left) |
| `macos-macos` Intel runners per pair | 2 | 1 |

The job timeout stays 30 minutes; the `max-parallel: 4` cap and its
worst case (four of five macOS runners) are unchanged.

## Tests

| Milestone | Tests |
| --- | --- |
| M0 | New in `test_e2e_matrix.py`: `test_macos_matrix_waits_twelve_minutes_and_role_1_covers_the_match`, `test_macos_macos_pairs_play_intel_against_apple_silicon`; the 20-minute test now checks the main matrix only; anchors through the GitHub markdown API |

## Decisions

| ID | Decision | Why |
| --- | --- | --- |
| D1 | Role 2 waits 12 minutes in the macOS matrix (owner, 2026-12-22) | Every macOS half that started in the window did so within 10.9 minutes; 10 would have lost that match, 15 adds cost to every miss |
| D2 | Role 1 gets 15 minutes, the wait plus the match (owner, 2026-12-22) | Workflow-only; stopping the timer on connect would change the agent. A miss where role 1 is the non-macOS half costs 15 minutes |
| D3 | `macos-macos` role 1 on Intel, role 2 on Apple Silicon (owner, 2026-12-22) | Keeps an Intel-against-Apple-Silicon match with one Intel runner per pair instead of two |
| D4 | Keep the main matrix's 20 minutes and every PR's macOS pairs (owner declined fewer pairs, macOS pairs only on `master`, and polling for the partner) | Coverage stays the same |
| D5 | Stacked on #75 (owner) | Same CI area as that pull request |
