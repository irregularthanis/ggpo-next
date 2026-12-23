# PROGRESS — Internet play for Vector War

Status: Merged (#15, 2026-11-12); open: M0-T01, M0-T05, M3-T03, M3-T05, M6-T01, M6-T03, M6-T04, M8-T08

[Product brief](PRD.md) · [Technical plan](TECH_PLAN.md)

## Milestones

### M0: Decisions and feasibility (spikes run in CI or a scratch account)

- [ ] M0-T01: Confirm the current always-free terms for D1 (VM shape,
  outbound allowance, region availability) and record them here.
- [x] M0-T06: D4 decided (2026-11-12): relay every matchmade session, 2–4
  players, lobby codes; direct hole punching becomes a later optimization.
- [x] M0-T07: D6 decided (2026-11-12): UDP hole punching with the relay as a
  live fallback, per pair, implemented in Vector War's path proxy (M8).
- [x] M0-T02: D2 decided: DuckDNS subdomain (no domain owned). Reserve the
  name; Actions reads the token from repository secrets.
- [ ] M0-T05: Oracle Container Instances test (findings so far in the
  [technical plan](TECH_PLAN.md#provider-decision-d1)). With Terraform in the
  free account, create a 1 OCPU / 1 GB `CI.Standard.A1.Flex` instance with a
  public IP, an ingress rule for one UDP port, and a UDP echo container. Pass if:
  1. it can be created from an Always Free-only account;
  2. a datagram sent from a home network is echoed back;
  3. the cost report shows $0 after 24 hours.
  If all pass, use Container Instances; otherwise keep the VM. Destroy the test
  instance afterwards.

### M1: Protocol and server (depends: M0)

- [x] M1-T01: Python and C++ protocol codecs consume the shared
  `protocol_vectors.json` contract (`vw_net_protocol`, `vectorwar_net_contract`).
- [x] M1-T02: `asyncio` server: pairing, expiry, rate limits, no amplification
  (two-player version 1, in #16).
- [x] M1-T03: Server unit tests registered in CTest.
- [x] M1-T04: Container image (non-root, read-only) with a build smoke test.
- [x] M1-T05: Protocol version 2: `JOIN` with group size and lobby code,
  `MATCH` with every player's relay port and platform, `BIND` / `BOUND`;
  vectors regenerated.
- [x] M1-T06: Lobbies: groups of 2–4 by lobby code and size, player numbering,
  expiry, limits.
- [x] M1-T07: Relay: port pool, `BIND` latching per destination port,
  forwarding with source rewrite, foreign traffic dropped, output never larger
  than input, per-player rate cap, session expiry.
- [x] M1-T08: Relay tests with real UDP sockets on loopback for 2 and 4
  players.

### M2: Infrastructure (depends: M0; parallel with M1)

- [x] M2-T01: `host` module: VM, firewall (UDP server port public, SSH from
  `admin_cidr`), cloud-init running the image by digest.
- [x] M2-T02: `dns` module: DuckDNS update from cloud-init (boot and every
  5 minutes), token from a secret.
- [x] M2-T03: `envs/prod` with remote state in free object storage and a
  committed provider lock file.
- [x] M2-T04: `terraform test` plan assertions (firewall, VM shape, image
  digest, DuckDNS update).
- [x] M2-T05: `terraform test` state assertions with mocked apply (outputs
  wired, DNS points at the VM IP from state).
- [x] M2-T06: Variable validation tests with `expect_failures`.
- [x] M2-T08: Firewall and cloud-init open the relay port range; tests and
  validation updated.
- [x] M2-T07: `infrastructure.yml` (fmt, validate, tflint, test, server tests,
  image build) with the **Complete infrastructure checks** aggregate.

### M3: Vector War client (depends: M1)

- [x] M3-T01: Portable socket/thread layer (`vw_udp`) and platform identity.
- [x] M3-T02: `vw_matchmaking`: resolve, join, match, bind to every relay
  port, hand off to GGPO on the same port with remote players at the relay.
- [ ] M3-T03: `vw_hello` for direct mode: platform exchange and nonce-based
  player order.
- [x] M3-T04: `--matchmaking HOST[:PORT] PLAYERS [LOBBY] LOCAL_PORT [--relay-only]`
  on the Win32 and SDL (Linux, Android) frontends through shared
  `matchmade.cpp`; headless `--matchmaking HOST:PORT PLAYERS LOBBY|- FRAMES
  RESULT.json [--relay-only]`; `vectorwar_matchmaking_loopback` plays 2, 3 and
  4 players with every pair direct plus 2 players relay-only; every group
  converges and the two-player checksum is frozen. Every existing argument
  form is unchanged.
- [ ] M3-T05: Codec, path-selector and proxy contracts plus real loopback
  server/session tests run through shared CTest registration. A portable
  fake-server client contract that can execute in cross-compiled Android
  remains open.

### M4: Start screen and legend on every client (depends: M3)

- [x] M4-T01: Embedded bitmap font for SDL; shared player-color accessor.
- [x] M4-T02: Windows start screen (Win32 dialog) with direct and
  Matchmaking.
- [x] M4-T03: Linux start screen (SDL form) with direct and Matchmaking.
- [x] M4-T04: Android launcher with direct and Matchmaking.
- [x] M4-T05: Platform legend in GDI and SDL, color-matched to ships.
- [x] M4-T06: Host contract tests for start screen mapping and legend on
  Windows, Linux and Android.

### M5: NAT traversal in CI (depends: M3, M1-T04)

- [x] M5-T01: Namespace topology with port-restricted cone and symmetric NAT
  and the server (`tests/nat/run_nat_matrix.py`, `nat-traversal.yml`). Full
  cone is not emulated; port-restricted is the stricter case.
- [x] M5-T02: 2-, 3- and 4-player sessions cover cone,
  symmetric and mixed router topologies; every group must agree and the
  portable two-player checksum is frozen.
- [x] M5-T03: `tc netem` applies 60 ± 15 ms delay, 2% loss and 1% reordering
  to a paced match; the selected direct or relay route is measured, gameplay
  converges, and the NAT workflow also runs weekly.

### M6: First manual run and trial (depends: M2, M4, M5)

- [x] M6-T00: Reusable **Deploy matchmaking server** workflow (`apply`, `plan`,
  `destroy`); trusted owner PRs plan with the pinned digest (a placeholder
  before #79) while separately building and smoke-testing the candidate image.
  Matching `master` merges publish the image and apply the pinned digest
  (since cc9acfe), verify DuckDNS plus lobby health, leave the service
  deployed, and manual destroy clears the record.
- [x] M6-T01: First `terraform apply` (deploy workflow or local); record the
  plan and outputs, verify the service, and leave it deployed. Use the manual
  `destroy` action only when intentionally taking the service down.
- [x] M6-T02: Set the compiled default server to the DuckDNS name
  (release builds on every platform, from `DUCKDNS_SUBDOMAIN`; 2026-11-18).
- [ ] M6-T03: Friends trial (checklist below), every platform pair in both
  player orders.
- [ ] M6-T04: Add **Complete infrastructure checks** to the `master` ruleset.
- [x] M6-T05: Add the post-apply multi-platform public game: Linux, Windows/MSVC,
  Android and macOS join one DuckDNS lobby and converge at frame 180 through forced OCI
  relay paths. Manual optional mode skips before builds when no server exists;
  post-apply required mode and every started match fail closed.

### M7: Documentation (depends: M6)

- [x] M7-T01: Developer Guide "Play Vector War over the Internet".
- [x] M7-T02: `doc/architecture/Matchmaking.md` (kept current as the client
  and frontends land).
- [x] M7-T03: `infra/terraform/README.md` covers local and workflow deployment,
  credentials, teardown, tests, and cost guardrails.
- [x] M7-T04: Testing.md and Matchmaking.md cover server, codec, proxy,
  session, NAT, impairment, infrastructure and deployment qualification.

### M8: Direct path negotiation (depends: M5, M6)

- [x] M8-T01: Protocol v3: `PEERS_REQUEST` (LAN candidate) and `PEERS`,
  shared vectors; v2 clients and servers keep relay-only behavior (server side;
  the C++ client decodes the same vectors in M8-T02).
- [x] M8-T02: Path proxy between GGPO's loopback endpoints and one public
  socket; inbound from relay and validated direct addresses; peer-reflexive
  candidates (`vw_path_proxy`; `vectorwar_net_proxy_loopback` with the real
  server: 2 and 3 players go direct, relay-only mode stays on the relay; the
  complete Vector War loopback additionally covers 4 players).
- [x] M8-T03: `PROBE`/`PROBE_ACK`/`KEEPALIVE` with SipHash MAC; unit tests
  for authentication and rejection (`src/apps/vectorwar/net/vw_path_probe`).
- [x] M8-T04: Per-peer path state machine with fake-clock tests (switch,
  hysteresis, fallback, backoff) (`vw_path_selector`; `vectorwar_net_contract`).
- [x] M8-T05: NAT matrix in CI: cone pairs go direct, same-LAN goes direct,
  symmetric/CGNAT stays on relay; all reach the frozen checksum.
- [x] M8-T06: Mid-match direct loss falls back without desync; relay loss
  while direct keeps the match running.
- [x] M8-T07: Path shown in the legend and, on Windows, route plus direct/relay
  RTT shown in the performance monitor; documentation and Windows contracts
  passed.
- [ ] M8-T08: Second friends trial: relay vs direct round-trip time per pair.

## Friends trial checklist

For each session, record:

| Field | Example |
| --- | --- |
| Group size, platforms and player order | 4 players: P1 Windows, P2 Android, P3 Linux, P4 Android |
| Each player's connection | Home fiber, home cable, mobile data, carrier-grade NAT |
| Mode and result | Matchmaking via relay: connected / failed with message; or direct `IP:PORT` |
| Active path per pair (after M8) | P1–P2 direct, P1–P3 relay (symmetric NAT) |
| Round-trip time through the relay and rollbacks (performance monitor) | 70 ms, occasional 2-frame rollbacks |
| Desync | None (checksums matched) |
| Notes | Router model, VPN in use, anything odd |

## Evidence ledger

| ID | Evidence | Result |
|---|---|---|
| M6-T01 | [Infrastructure run `51164493736`](https://github.com/irregularthanis/ggpo-next/actions/runs/51164493736) | `master` applies succeed and leave the service deployed: "Apply complete! Resources: 0 added, 0 changed, 0 destroyed" |
| M1-T01, M3-T01 | [`vw_net_protocol`](../../../src/apps/vectorwar/net/vw_net_protocol.cpp), [`vw_udp`](../../../src/apps/vectorwar/net/vw_udp.cpp), [`vectorwar_net_contract`](../../../tests/vectorwar/net_contract_test.cpp) | Implemented in the shared client and exercised by CTest |
| M5-T02 (local) | `python3 tests/vectorwar/run_matchmaking_loopback.py ...` | 2/3/4-player real UDP sessions passed; every peer in each group agreed and the two-player checksum was `b3381958` |
| M5-T02, M5-T03 | [NAT run `43611369802`](https://github.com/irregularthanis/ggpo-next/actions/runs/43611369802), [`run_nat_matrix.py`](../../../tests/nat/run_nat_matrix.py), [`nat-traversal.yml`](../../../.github/workflows/nat-traversal.yml) | PASS: 2–4 players, mixed NAT, fallback, server loss and paced impairment converged under the hosted root-only matrix |
| M8-T07 | [Windows run `43611369777`](https://github.com/irregularthanis/ggpo-next/actions/runs/43611369777), [`MatchmadeFillLegend`](../../../src/apps/vectorwar/matchmade.cpp), [`ggpoutil_perfmon_update_paths`](../../../src/apps/vectorwar/ggpo_perfmon.cpp) | PASS: route/RTT display integration and Windows compatibility contracts |
