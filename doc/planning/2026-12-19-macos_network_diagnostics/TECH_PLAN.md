# TECH_PLAN — Diagnose the intermittent macOS loopback failures

Status: Merged (#59, 2026-12-20)

[Product brief](PRD.md) · [Progress](PROGRESS.md)

## Contents

- [Verified baseline](#verified-baseline)
- [Design](#design)
- [Tests](#tests)
- [Decisions](#decisions)

## Verified baseline

| Fact | Where |
| --- | --- |
| The harness reserves each port by binding `127.0.0.1:0`, then closes it before the peer starts | [`run_peer_smoke.py`](../../../tests/smoke/run_peer_smoke.py) `reserve_udp_port` |
| Peers bind `INADDR_ANY` with `SO_REUSEADDR` | [`platform_posix.cpp`](../../../src/lib/ggpo/platform_posix.cpp) `OpenAndBind` |
| No silent move to another port: `retries` is 0, and a failed bind asserts | [`udp.cpp`](../../../src/lib/ggpo/network/udp.cpp) |
| `ggpo.log=1` writes `log-<pid>.log` in the working directory: bind, every send and `recvfrom` with addresses, sync steps | [`log.cpp`](../../../src/lib/ggpo/log.cpp), [`udp.cpp`](../../../src/lib/ggpo/network/udp.cpp), [`udp_proto.cpp`](../../../src/lib/ggpo/network/udp_proto.cpp) |
| macOS tests run with `ctest --parallel 3` | [`macos-compatibility.yml`](../../../.github/workflows/macos-compatibility.yml) |

## Design

| Artifact | Change |
| --- | --- |
| [`macos-network-diagnostics.yml`](../../../.github/workflows/macos-network-diagnostics.yml) | New, `workflow_dispatch` only: the macOS universal build, then a matrix of 4 runner types x `--parallel` 1 and 3, `max-parallel: 4` |
| [`macos_network_repeat.sh`](../../../.github/ci/macos_network_repeat.sh) | New: repeats `ctest -L 'network|embedder'` with `ggpo.log=1`, samples `lsof -iUDP` each second, keeps each failure's logs, writes the job summary |
| [`affected_areas.py`](../../../.github/ci/affected_areas.py) | The workflow routes to no build (the script already did, as `.github/ci/*`) |
| [CIWorkflows.md: macOS network diagnostics](../../architecture/CIWorkflows.md#macos-network-diagnostics), [Testing.md](../../architecture/Testing.md) | The workflow, its evidence files, the test row |

```mermaid
flowchart LR
    B["Universal build<br/>(macos-15)"] --> M["4 runner types<br/>x 1 or 3 at a time"]
    M --> L["iterations x<br/>ctest -L network|embedder<br/>with ggpo.log=1"]
    L --> E(["diag/: logs of each failure,<br/>UDP sockets, summary"])
```

A failing iteration's evidence answers, for each peer: which port it bound
(`Udp bound to port`), whether its sync requests left (`sent packet ... to`),
whether anything came back and from where (`recvfrom returned ... from`), and,
from `udp-sockets.txt`, whether another process held its port.

## Tests

[`test_macos_network_diagnostics.py`](../../../.github/ci/tests/test_macos_network_diagnostics.py):

| Case | Expected |
| --- | --- |
| Iterations 2 and 4 of 4 fail (stub `ctest`) | `fail-2/` and `fail-4/` with only their own GGPO log and `LastTest.log`; 2 lines in `failures.txt`; summary "2 of 4" with a per-test count; exit 0 |
| Every iteration | `ggpo.log=1` in the environment, `-L network|embedder`, the requested `--parallel` |
| No failures | No `fail-*`, summary "0 of 3", no table |
| Sampling | `udp-sockets.txt` holds the `lsof` output |
| Workflow | Manual only; all four runner types x 1 and 3; `max-parallel` at most 4; uploads `diag` always |

Plus `test_macos_network_diagnostics_run_no_build` in
[`test_affected_areas.py`](../../../.github/ci/tests/test_affected_areas.py);
it and the existing every-workflow-has-an-area test fail without the new
routing entry.

## Decisions

| ID | Decision | Choice |
| --- | --- | --- |
| T1 | Change the harness to log ports | No: GGPO's own log records the bound port and every packet, so the workflow needs no product or harness change, and this PR runs no build |
| T2 | Labels | `network` and `embedder`: `close-notice` is labelled `embedder`, not `network` |
| T3 | Cost | 8 jobs, roughly 20–40 minutes each at 25 iterations; started by hand only |
