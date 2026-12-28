# Matchmaking, relay and hole punching

## Contents

- [Purpose and boundaries](#purpose-and-boundaries)
- [Components](#components)
- [Session flow](#session-flow)
- [Protocol](#protocol)
- [Relay forwarding](#relay-forwarding)
- [Hole punching with relay fallback](#hole-punching-with-relay-fallback)
  - [Placement](#placement)
  - [Candidates](#candidates)
  - [Probes](#probes)
  - [Path selection](#path-selection)
  - [NAT outcomes](#nat-outcomes)
- [Safety](#safety)
- [Compatibility](#compatibility)
- [Server and deployment](#server-and-deployment)
- [Testing](#testing)
  - [NAT matrix results](#nat-matrix-results)
- [Limits](#limits)

## Purpose and boundaries

Vector War players on different home networks, mobile data or carrier-grade
NAT can play over the Internet without port forwarding or a VPN. A small
lobby and relay server groups 2 to 4 players and relays their traffic; once a
session runs, each pair of players tries a direct path (UDP hole punching) and
uses it while it is healthy, keeping the relay as a live fallback.

All of this lives in the **Vector War sample** and the **matchmaking server**.
The GGPO library is unchanged: no code, public API, ABI, export or wire-format
change. GGPO itself still knows nothing about matchmaking, relays or NAT
traversal ([Overview](Overview.md)); it sees every remote player at an ordinary
`IP:PORT`. Vector War's direct `IP:PORT` mode, without a server, works exactly
as before.

Plan and decisions: [internet play plan](../planning/2026-11-11-internet_play/TECH_PLAN.md)
(D4 relay, D6 hole punching with relay fallback).

## Components

| Component | Responsibility | Source |
| --- | --- | --- |
| Lobby and relay server | Groups 2-4 players by lobby code and size, allocates one relay port per player, forwards datagrams between bound members, hands out hole-punching candidates | [`services/matchmaking`](../../services/matchmaking/README.md) (Python, `asyncio`) |
| Protocol codec (client) | Encodes and decodes every server message byte for byte like the server | [`vw_net_protocol`](../../src/apps/vectorwar/net/vw_net_protocol.h) |
| Matchmaking client | `JOIN` until `MATCH`, `BIND` to every relay port, `PEERS_REQUEST` for candidates | [`vw_matchmaking`](../../src/apps/vectorwar/net/vw_matchmaking.h) |
| Probes | 32-byte `PROBE`, `PROBE_ACK`, `KEEPALIVE` with a SipHash-2-4 MAC keyed by the session token | [`vw_path_probe`](../../src/apps/vectorwar/net/vw_path_probe.h), [`vw_siphash`](../../src/apps/vectorwar/net/vw_siphash.h) |
| Path selector | Per-peer choice between the relay and direct candidates | [`vw_path_selector`](../../src/apps/vectorwar/net/vw_path_selector.h) |
| Path proxy | Owns the public socket; sits between GGPO and the network on its own thread | [`vw_path_proxy`](../../src/apps/vectorwar/net/vw_path_proxy.h) |
| Frontend glue | `--matchmaking` for the Win32, SDL (Linux, Android, macOS) and headless frontends: resolve, matchmake, start the proxy, build GGPO's player list | [`matchmade`](../../src/apps/vectorwar/matchmade.h) |
| Sockets and threads | Non-blocking IPv4 UDP, `select`, mutex, thread for Windows and POSIX | [`vw_udp`](../../src/apps/vectorwar/net/vw_udp.h) |
| Infrastructure | Oracle Cloud always-free VM, DuckDNS name, Terraform, deploy workflow | [`infra/terraform`](../../infra/terraform/README.md) |

The client modules form the `VectorWarNet` static library
([`src/apps/vectorwar/CMakeLists.txt`](../../src/apps/vectorwar/CMakeLists.txt)),
C++98 and free of GGPO, so they build on every supported platform.

## Session flow

```mermaid
sequenceDiagram
    participant A as Player 1<br/>proxy
    participant S as Server<br/>lobby + relay
    participant B as Player 2<br/>proxy

    A->>S: JOIN(group 2, lobby)
    S-->>A: WAITING(1 of 2)
    B->>S: JOIN(group 2, lobby)
    S-->>A: MATCH(player 1, token,<br/>relay ports)
    S-->>B: MATCH(player 2, token,<br/>relay ports)
    A->>S: BIND(token, 1) to R[2]
    B->>S: BIND(token, 2) to R[1]
    S-->>A: BOUND
    S-->>B: BOUND
    A->>S: PEERS_REQUEST(token, 1, LAN)
    B->>S: PEERS_REQUEST(token, 2, LAN)
    S-->>A: PEERS(public + LAN<br/>of every member)
    S-->>B: PEERS
    Note over A,B: GGPO starts, traffic flows through the relay
    A->>B: PROBE (direct, both ways)
    B->>A: PROBE_ACK
    Note over A,B: validated and healthy:<br/>the pair switches to direct
```

Every message is sent from the same UDP socket, the proxy's public socket, so
the relay binding, the server-observed public address and the direct path all
share one NAT mapping.

## Protocol

Every datagram starts with an 8-byte header: magic `VWMM`, version, type, two
reserved zero bytes. Integers are little-endian.

| Type | Message | Version | Direction | Purpose |
| --- | --- | --- | --- | --- |
| 1 | `JOIN` | 2 | client → lobby | Group size 2-4, optional lobby code; padded to 64 bytes |
| 2 | `WAITING` | 2 | lobby → client | Players joined so far |
| 3 | `MATCH` | 2 | lobby → client | Player number, session token, every player's relay port and platform (44 bytes) |
| 4/5 | `BIND` / `BOUND` | 2 | client ↔ relay port | Latch the client's exact source address per relay port |
| 6 | `HELLO` | 2 | peer ↔ peer | Reserved for a direct `IP:PORT` platform exchange; encoded and tested, but no frontend sends it yet (see [Limits](#limits)) |
| 7 | `ERROR` | 2 | lobby → client | Version mismatch, rate limited, server full, relay busy (since the fourth audit pass) |
| 8 | `PEERS_REQUEST` | 3 | client → lobby | Token, player, LAN address; padded to 68 bytes |
| 9 | `PEERS` | 3 | lobby → client | Each member's public and LAN candidates (68 bytes) |
| 10 | `LEAVE` | 2 | client → lobby | Since 1.1.0: withdraws the player that joined with this nonce; sent on cancel, timeout and failure; never answered (20 bytes) |

`JOIN`, `MATCH` and `HELLO` carry a one-byte platform ID, used only for the
legend:

| ID | Platform |
| --- | --- |
| 0 | unknown |
| 1 | Windows |
| 2 | Linux |
| 3 | Android |
| 4 | macOS |

The server never interprets the ID: it copies each player's byte into
`MATCH`. A new platform therefore needs no server update, and a client that
predates an ID shows that player as `unknown`.

While waiting, a client re-sends `JOIN` every 500 ms; the lobby drops a
player after 2 s without one (10 s before 1.1.0), or at once on `LEAVE`, and
matches only players seen within those 2 s. A rate-limited `JOIN` still
counts as seen, and a `JOIN` that arrives after its own `LEAVE` is ignored
for 2 s, so a reordered datagram cannot queue the player again (both since
the fourth audit pass). The client's answers to the
lobby, since 1.1.0:

| Lobby answer | Client |
| --- | --- |
| `ERROR` server full | Stops at once: "the matchmaking server is full, try again later" |
| `ERROR` rate limited | Keeps waiting and re-sends `JOIN` every second; a timeout then reads "timed out waiting for other players (the server was rate limiting)" |
| `ERROR` relay busy | The group filled while every relay port was taken; only the player whose `JOIN` completed it is told. Keeps waiting and re-sends every second, and the group matches once ports are free; a timeout reads "timed out waiting for other players (no relay ports were free)". Before the fourth audit pass the server sent "server full" to every member, which ended matchmaking for all of them |
| `ERROR` version mismatch | Stops: "the server speaks another protocol version" |
| `MATCH` for another group size | Stops: "the server matched a group of another size" |

Cancel works at every step, binding and candidates included, and sends
`LEAVE`. Before 1.1.0 the client ignored "server full" and "rate limited",
waited 120 s and reported a timeout, and the start screen did not respond
while binding (up to 13 s).

The shared vectors in
[`protocol_vectors.json`](../../services/matchmaking/protocol_vectors.json)
are decoded by both the Python server tests and the C++ client tests, so the
two implementations cannot drift apart.

## Relay forwarding

For a session with players `1..N` and relay ports `R[1..N]`, a datagram from
player `i` arriving at `R[k]` is forwarded unchanged **from** `R[i]` **to**
player `k`. Player `k` therefore sees it coming from `server:R[i]`, exactly
the endpoint configured for player `i`, so GGPO's per-endpoint state needs no
change. Only addresses that bound with the session token are forwarded, only to
other members; a session ends after 30 s idle or 2 hours.

## Hole punching with relay fallback

### Placement

```mermaid
flowchart LR
    GGPO["GGPO<br/>(unchanged)<br/>own local port"]
    Proxy["Path proxy thread<br/>one public UDP socket<br/>PathSelector per peer"]
    Relay["Relay<br/>server:R[k]"]
    Peer["Peer k<br/>public / LAN /<br/>peer-reflexive address"]
    GGPO <-->|"loopback:<br/>127.0.0.1:L[k]<br/>per remote player"| Proxy
    Proxy <-->|"relay path<br/>(always bound)"| Relay
    Proxy <-->|"direct path<br/>(when validated)"| Peer
```

- GGPO binds its own free local port and is configured with remote player `k`
  at `127.0.0.1:L[k]`, a loopback socket owned by the proxy. It never sees an
  address change.
- **Outbound:** a GGPO datagram arriving on `L[k]` (only from GGPO's own port)
  is sent on peer `k`'s active route.
- **Inbound:** datagrams from `server:R[k]` or from a validated direct address
  of peer `k` are delivered to GGPO from `L[k]`; anything else is dropped. Both
  routes are always accepted, so each side switches independently and no switch
  handshake exists.
- The proxy runs on its own thread so the game loop, which may block in GGPO
  for up to a frame, never delays forwarding.

### Candidates

| Index | Candidate | Source |
| --- | --- | --- |
| 0 | Relay `server:R[k]` | `MATCH`; always present, the start route and fallback |
| 1.. | Peer's public address | `PEERS`: where the server saw the peer's `PEERS_REQUEST` come from |
| 1.. | Peer's LAN address | `PEERS`: RFC 1918 address reported by the peer (same-network play) |
| 1.. | Peer-reflexive address | An authenticated probe arriving from an address the server did not advertise |

Two players can advertise the same LAN address: home networks often reuse
the same private address and port. GGPO data from such an address goes to the
player validated there; before the fifth audit pass the proxy stopped at the
first player with that candidate, validated or not, and dropped the data.

### Probes

32 bytes: magic `VWPATH01`, type, sender, receiver, a reserved byte, sequence,
send time, a session tag and a SipHash-2-4 MAC keyed by the session token. The
magic separates them from GGPO datagrams without framing game data. A `PROBE`
is answered with a `PROBE_ACK` echoing its sequence and time. Probes through
the relay measure the relay's round trip and double as keepalives.

### Path selection

```mermaid
stateDiagram-v2
    [*] --> Relay
    Relay --> Direct: validated both ways and<br/>RTT at most 5 ms above relay<br/>for 3 consecutive acks
    Direct --> Relay: silent for 500 ms, or<br/>RTT 20 ms above relay<br/>for 3 acks
```

- A direct candidate is **validated** once our probe is acknowledged *and* the
  peer's own probe arrived from it, so both NAT directions are open.
- A healthy direct path is preferred even at equal latency, because it takes
  the server off the data path. The wider fallback margin prevents flapping.
- After a fallback, the gaps between probes of that candidate grow 500 ms,
  500 ms, 1 s, 2 s, 4 s, then 5 s, and reset when it validates again.
- Round-trip times come from a 1 ms clock on every platform; on Windows that
  is the performance counter since 1.1.0 (before, `GetTickCount` moved in
  10-16 ms steps, coarser than the 5 ms switch margin).
- GGPO's rollback absorbs the datagrams lost during a switch.

### NAT outcomes

| Router pair | Route |
| --- | --- |
| Full-cone or port-restricted on both sides | Direct |
| Same LAN | Direct through the LAN candidate |
| Different mapping per destination (peer-reflexive) | Direct when the peer's probe reveals a reachable address |
| Symmetric on one or both sides, carrier-grade NAT | Relay for the whole match |
| Direct path lost mid-match | Relay within about 500 ms, then direct again when probes recover |
| Relay lost while direct | The match continues direct |

## Safety

- **No amplification:** only a full 64-byte `JOIN` and a 68-byte
  `PEERS_REQUEST` for a live session get a lobby reply, and no reply is larger
  than its request; `BOUND` equals `BIND`; `PEERS` equals `PEERS_REQUEST`;
  `LEAVE` gets none; forwarding never sends more bytes than it received.
- **No open proxy:** the relay forwards only between token-bound members.
- **No probe hijacking:** probes are authenticated, and an acknowledgement
  counts only if it echoes a probe sent to that exact address within 2 s.
- **No aiming at third parties:** the server relays only RFC 1918 LAN
  candidates, so a member cannot point the others' probes at an arbitrary host.
- Rate limits per client (IP and port: 10 per second, burst 20) and per IP
  (200 per second, burst 400, so about 100 players behind one carrier-grade
  NAT can wait at once; before 1.1.0 one bucket per IP let 5 wait), version
  errors included. Capped queues, session expiry, and no logged addresses.
- **Flood cost:** since 1.1.0 expiry runs at most once a second instead of on
  every datagram, a `PEERS_REQUEST` gets a rate-limit bucket only for a live
  session, and the bucket table holds at most 65,536 sources (new sources are
  dropped while it is full). Before, a spoofed flood from 50,000 addresses
  cost about 1 ms per datagram, slowing the relay too.
- **What a spoofed flood still does:** UDP source addresses can be forged,
  so a flood that forges a player's address (or IP) empties that client's
  (or IP's) bucket: the player sees "rate limited", keeps waiting and may
  time out with "(the server was rate limiting)". A flood from more than
  65,536 forged sources fills the bucket table, and new players get no
  answer until buckets go idle (10 s): they see "matchmaking server
  unreachable". Players already waiting or matched keep their buckets and
  are not affected. A return-routability cookie, which a forged source
  cannot echo, would close this; it is a protocol change planned after
  1.1.0.

## Compatibility

| Party | Behavior |
| --- | --- |
| GGPO library | Unchanged; other applications are unaffected |
| Vector War direct `IP:PORT` mode | Unchanged; no server, proxy or probes involved |
| v2 client, v3 server | Never sends `PEERS_REQUEST`; relay only |
| v3 client, v2 server | `PEERS_REQUEST` is never answered; relay only |
| `--relay-only` | Candidates are ignored; every pair stays on the relay |
| 1.1.0 client, older server | `LEAVE` is dropped; a cancelled player expires after 10 s there |
| Older client, 1.1.0 server | No `LEAVE`; a cancelled player expires after 2 s. "Relay busy" is an unknown error code to it: it keeps waiting and re-sends every 500 ms |

On the network, GGPO's datagrams are unchanged byte for byte; probe datagrams
appear only between v3 clients in matchmade sessions.

## Server and deployment

The server is plain Python 3 with no third-party dependencies, shipped as an
unprivileged, read-only container image for amd64 and arm64
(`ghcr.io/irregularthanis/ggpo-matchmaking`). It runs on one Oracle Cloud
always-free Ampere A1 VM, with UDP 7100 for the lobby and 7101-7499 for the
relay, behind a DuckDNS name.

- **Up and down:** a matching merge to `master` applies it automatically
  through the Infrastructure workflow (pull requests by the owner get a plan);
  it can also be run locally with Terraform, or with the manual
  **Deploy matchmaking server** workflow (`apply`, `plan`, `destroy`).
- **DNS:** the VM updates its own DuckDNS record 30 s after boot and every
  5 minutes. After `apply` the workflow waits for the record and a lobby
  answer; `destroy` clears the record so the name never points at a released
  IP.

Details: [`infra/terraform/README.md`](../../infra/terraform/README.md).

## Testing

| Test | What it proves |
| --- | --- |
| `matchmaking_server_contract` | Server protocol rules and vectors, lobby grouping, relay latching and forwarding for 2 and 4 players, candidate exchange and filtering, expiry, rate limits; real sockets on loopback. Since 1.1.0 also `LEAVE`, the 2 s expiry between sweeps, 20 clients behind one IP, the per-IP cap, and the flood cost (no bucket for an unknown token, one sweep per second, the source cap, rate-limited version errors) |
| `vectorwar_net_contract` | C++ codec against the shared vectors (`LEAVE` included), the SipHash reference vector, probe authentication and tamper rejection, and every path-selector scenario on a fake clock |
| `vectorwar_net_proxy_loopback` | Real server and one path proxy per player with a stand-in for GGPO: 2 and 3 players switch to direct with data flowing throughout; with direct disabled everything stays on the relay. Against a scripted lobby: "server full" stops at once, "rate limited" slows `JOIN` to every second, a `MATCH` of another size is refused, Cancel works while binding, each of them sends `LEAVE`, and the clock moves in steps of at most 2 ms |
| `vectorwar_matchmaking_server_start` | The loopback tests' server helper: a contiguous block of free relay ports, the real server listening on every port before any player starts, a restart on new ports when a relay port was taken, and the server's output when it never listens or keeps exiting |
| `vectorwar_matchmaking_loopback` | Real server and real Vector War sessions: 2, 3 and 4 players with every pair direct, 3 players where one is frozen for 1.5 s once all are done (POSIX) and every pair must recover to direct, and 2 players relay-only; every group converges and two players reach portable frozen checksum `b3381958`. All players run under the completion barrier, so none leaves while another is still recovering. Both loopback tests start the server through [`matchmaking_server.py`](../../tests/vectorwar/matchmaking_server.py), which reserves free contiguous ports, waits for the server's `lobby on` line, restarts it on new ports if one was taken, and shows its output when a session fails |
| `NAT traversal` workflow ([`run_nat_matrix.py`](../../tests/nat/run_nat_matrix.py)) | Linux network namespaces with emulated routers: cone NAT is `MASQUERADE`, symmetric is `MASQUERADE --random-fully`, and routers drop unsolicited inbound UDP. Nine scenarios, listed below |
| `Infrastructure` workflow | Terraform `fmt`, `validate`, `terraform test` with mocked providers, `tflint`, server tests, multi-arch image smoke |
| `Public multi-platform game` workflow | Freshly resolves DuckDNS, probes the deployed lobby, then requires every platform with a Vector War build to converge in one forced-relay match; optional manual runs skip before launch when no server is deployed |

`vectorwar_net_proxy_loopback` runs on every native build, MinGW included;
`vectorwar_matchmaking_loopback` runs on Linux, Windows MSVC and macOS, since
MinGW builds no Vector War. A cross-compiled Android build cannot reach the
build host's loopback server. See [Testing](Testing.md).

### NAT matrix results

| Scenario | Outcome checked |
|---|---|
| cone-cone | Both directions direct; frozen checksum `b3381958` |
| symmetric-symmetric | Relay for the whole match |
| cone-symmetric | Recorded only; currently stays on the relay |
| same-lan | Direct over the RFC1918 LAN candidate |
| three-players-mixed | Cone pair direct, pairs with the symmetric player on the relay |
| four-players-mixed | Four peers across two cone and two symmetric routers converge to one checksum; the cone pair is direct and restrictive pairs remain available through the relay |
| impaired-cone-cone | A paced match under 60 ± 15 ms WAN delay, 2% loss, and 1% reordering selects a measured direct or relay path and converges |
| direct-cut-mid-match | Direct, then the router path is cut at 8 s: falls back to the relay (1 switch, 1 fallback) and both peers converge |
| server-lost-while-direct | Server killed at 8 s while direct: the match finishes direct |

Timed and impaired scenarios set `VW_HEADLESS_FRAME_MS=16` so route health,
fallback and rollback are exercised against real elapsed time; without it the
headless loop is unpaced. The workflow also runs weekly so impairment coverage
does not depend on a networking-code change.

## Limits

- The NAT matrix runs only on Linux in CI because namespaces and `tc netem`
  require root; real carrier-grade and mobile networks remain manual trials.
- IPv4 only, like GGPO's endpoints.
- A player who cancels after `MATCH` never synchronizes, and GGPO has no
  timeout while synchronizing (its disconnect timeout starts once a peer is
  running). Since the fifth audit pass the Vector War frontends give up 15 s
  after the match without GGPO's `RUNNING` event and say the other players did
  not connect, as the headless runner already did; before, the others waited at
  "Connecting to peers" until they quit. `LEAVE` only stops the lobby from
  matching or re-sending to that player.
- GGPO's local port is found by opening and closing a socket on every
  interface; another program can take it before GGPO binds it, and GGPO then
  stops on an assertion (a failed bind is an `ASSERT` in the library, not an
  error code).
- No port prediction for symmetric NAT; such pairs stay on the relay.
- Peer platforms in direct play are not exchanged, so peers show `unknown`
  there. Matchmade routes and RTTs are visible in the Windows performance
  monitor; SDL frontends currently expose the route in the in-game legend.
