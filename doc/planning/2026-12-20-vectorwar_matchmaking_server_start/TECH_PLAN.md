# TECH_PLAN — Loopback tests start the matchmaking server reliably

Status: Merged (#63, 2026-12-20)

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
| The server binds the lobby and then every relay port before logging `lobby on HOST:PORT/udp, N relay ports` | [`server.py`](../../../services/matchmaking/matchmaking/server.py) `Server.start`, `serve` |
| A relay port already in use makes the server exit at startup | `test_taken_relay_port_restarts_on_new_ports`: attempt 1 exits, attempt 2 listens |
| A player gives up with "matchmaking server unreachable" after 5 s without any answer | [`vw_matchmaking.cpp`](../../../src/apps/vectorwar/net/vw_matchmaking.cpp) `server_timeout_ms(5000)` |
| Both loopback tests used `free_ports(1 + players)`, relay range `min..min+players-1`, `sleep(0.5)`, `stdout=PIPE` | [`run_matchmaking_loopback.py`](../../../tests/vectorwar/run_matchmaking_loopback.py), [`run_proxy_loopback.py`](../../../tests/vectorwar/run_proxy_loopback.py) |

## Design

| Artifact | Change |
| --- | --- |
| [`matchmaking_server.py`](../../../tests/vectorwar/matchmaking_server.py) (new) | `reserve_ports(n)`: a lobby port and a contiguous relay block, all bound at once to check them; `running_server(services, n)`: server output to a file, wait up to 20 s for `lobby on`, up to 3 starts on new ports if it exits first, otherwise `ServerStartError` with its output; stops the server on exit |
| Both loopback tests | Use `running_server`; print the server output when a session fails |
| [`tests/CMakeLists.txt`](../../../tests/CMakeLists.txt) | New `vectorwar_matchmaking_server_start` (portable; matchmaking) |

```mermaid
sequenceDiagram
    participant T as Loopback test
    participant H as running_server
    participant S as Matchmaking server
    participant P as Players
    T->>H: running_server(services, players)
    loop up to 3 starts
        H->>H: reserve lobby + contiguous relay block (bound, then released)
        H->>S: start, output to a file
        alt "lobby on" logged
            S-->>H: listening on every port
        else server exited (a port was taken)
            H->>H: keep its output, try new ports
        end
    end
    H-->>T: server.port
    T->>P: start players
    Note over T,S: on a failed session the test prints server.output()
```

## Before and after

```python
# before
lobby_port, *relay = free_ports(1 + players)
first = min(relay)
server = subprocess.Popen([..., "--relay-ports", f"{first}-{first + players - 1}"],
                          cwd=services, stdout=subprocess.PIPE, ...)
time.sleep(0.5)
try:
    ...  # players
finally:
    server.terminate()

# after
with running_server(services, players) as server:
    try:
        return _play(headless, server.port, players, ...)
    except BaseException:
        print(f"--- matchmaking server output ---\n{server.output()}")
        raise
```

## Tests

| Test | Cases |
| --- | --- |
| [`test_matchmaking_server.py`](../../../tests/vectorwar/test_matchmaking_server.py) | A contiguous free block and a separate lobby; a block with a taken neighbour is skipped; the real server listens on every port and stops on exit; a held relay port makes the real server exit and the helper restart it on new ports; a silent server fails after the timeout with its output; a server that always exits reports every attempt |
| `vectorwar_matchmaking_loopback`, `vectorwar_net_proxy_loopback` | Unchanged rounds, now through the helper |

## Decisions

| ID | Decision | Choice |
| --- | --- | --- |
| T1 | How to know the server is up | Its own `lobby on` log line, which follows every bind; no protocol probe needed |
| T2 | Port races | Check ports by binding them, then restart on new ports if the server still loses one: up to 3 starts |
| T3 | Start timeout | 20 s, well above a cold Python start on a busy macOS runner; the test timeouts (300 s, 120 s) are unchanged |
| T4 | Scope | Both loopback tests share the helper; the NAT matrix starts its server inside namespaces and is left alone |
