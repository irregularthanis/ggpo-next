# Vector War lobby and relay server

Groups 2 to 4 Vector War players and relays GGPO's packets between them, so
friends behind any kind of router (including mobile data and carrier-grade NAT)
can play without a VPN. GGPO is unchanged: on each client a path proxy gives
GGPO one loopback endpoint per remote player and forwards it to that player's
`server:relay_port`, or a direct path once one is validated. See the
[internet play plan](../../doc/planning/2026-11-11-internet_play/TECH_PLAN.md#relay-forwarding).

| Path | Contents |
| --- | --- |
| [`matchmaking/protocol.py`](matchmaking/protocol.py) | Version-2 wire format: `JOIN`, `WAITING`, `MATCH`, `BIND`, `BOUND`, `HELLO`, `ERROR`, `LEAVE`; version 3 adds the hole-punching candidates `PEERS_REQUEST` and `PEERS` |
| [`matchmaking/matchmaker.py`](matchmaking/matchmaker.py) | Lobbies: groups of 2-4 by lobby code and size, expiry, rate limits; hole-punching candidates per session |
| [`matchmaking/relay.py`](matchmaking/relay.py) | Relay port pool, `BIND` latching, forwarding with source rewrite, caps, expiry |
| [`matchmaking/server.py`](matchmaking/server.py) | `asyncio` UDP front end: lobby port plus one socket per relay port |
| [`protocol_vectors.json`](protocol_vectors.json) | Encoded examples shared with the C++ client tests |
| [`tests/`](tests) | Unit tests and real-socket loopback tests for 2 and 4 players, registered in CTest as `matchmaking_server_contract` |

## Contents

- [How a session works](#how-a-session-works)
- [Run locally](#run-locally)
- [Rules the tests enforce](#rules-the-tests-enforce)

## How a session works

1. Each client sends `JOIN` (group size 2-4, optional lobby code) to the lobby
   port from its public UDP port, which its path proxy keeps for the relay
   and direct paths (GGPO binds a separate local port).
2. When the group is full, every member gets `MATCH`: its player number, a
   secret session token, and each player's relay port `R[j]` and platform.
3. Each client sends `BIND(token, me)` to every other player's relay port and
   waits for `BOUND`. The relay records the exact source address per port.
4. GGPO starts with each remote player `k` at a loopback endpoint of the
   path proxy, which sends to `server:R[k]`. A packet from player `i`
   arriving at `R[k]` is forwarded unchanged from `R[i]` to player `k`, whose
   proxy recognizes `server:R[i]` and hands it to GGPO from player `i`'s
   loopback endpoint.
5. Version-3 clients then send `PEERS_REQUEST(token, me, LAN address)` to the
   lobby port from the same socket and get `PEERS`: every member's public
   address (as the server saw that member's request) and private LAN address.
   They use these candidates to punch direct paths and keep the relay as the
   fallback ([direct path negotiation](../../doc/planning/2026-11-11-internet_play/TECH_PLAN.md#direct-path-negotiation)).
   A version-2 server never answers, and the client stays on the relay.

## Run locally

```bash
python3 -m matchmaking --port 7100 --relay-ports 7101-7499   # from this directory
python3 -m unittest discover -s tests -t .                   # tests
docker build -t ggpo-matchmaking .                           # container
docker run --rm --network host --read-only ggpo-matchmaking
```

## Rules the tests enforce

- Only a full 64-byte `JOIN` and a 68-byte `PEERS_REQUEST` for a live session
  get a lobby reply, and no reply is larger than its request; `LEAVE` gets
  none; `BOUND` is the same size as `BIND`; forwarding never sends more bytes
  than it received. Nothing amplifies traffic.
- Requests are rate limited per client (IP and port, 10 per second) and per IP
  (200 per second), so players behind one carrier-grade NAT can queue
  together; version errors are rate limited too. At most 65,536 sources are
  tracked, and an unknown session token gets no bucket. Expiry runs at most
  once a second, so a datagram's cost does not grow with the sources seen.
- Groups form first come, first served within one lobby code and size; earlier
  joiners get lower player numbers.
- Only addresses that bound with the session token are forwarded, only to
  other members of the same session; per-player forwarding rate cap.
- Waiting clients leave on `LEAVE`, or expire after 2 s without a `JOIN`
  (clients re-send every 500 ms, every second while rate limited; a limited
  `JOIN` still counts), and only clients seen within those 2 s are matched
  and counted in `WAITING`. A `JOIN` that arrives after its own `LEAVE` is
  ignored for 2 s. A group that fills while every relay port is taken keeps
  waiting: the sender of the last `JOIN` gets "relay busy" and the next
  `JOIN` tries again (before the fourth audit pass every member got "server
  full", which ends matchmaking on 1.1.0 clients). Sessions expire after 30 s
  without traffic or 2 hours in total, and their ports return to the pool.
- No player addresses are logged.
- `PEERS` is exactly the size of `PEERS_REQUEST`; only members holding a live
  session's token get an answer, and unknown tokens get none. Only RFC 1918
  LAN addresses are passed on, so a member cannot aim the others' probes at an
  arbitrary host. Candidates end with their relay session.
