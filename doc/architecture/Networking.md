# Networking architecture

## Contents

- [Network boundaries](#network-boundaries)
- [Transport and endpoint model](#transport-and-endpoint-model)
- [Peer state machine](#peer-state-machine)
- [Wire messages](#wire-messages)
- [Input delivery and acknowledgement](#input-delivery-and-acknowledgement)
- [Quality and time synchronization](#quality-and-time-synchronization)
- [Disconnect handling](#disconnect-handling)
- [Security boundary](#security-boundary)

## Network boundaries

GGPO's network layer consists of a shared UDP socket and one `UdpProtocol`
instance per remote player or spectator. The application supplies peer IP
addresses and ports through [`GGPOPlayer`](../../src/include/ggponet.h).

```mermaid
flowchart LR
    Backend["Peer2Peer<br/>Backend"]
    Poll["Poll loop"]
    UDP["Udp<br/>one local<br/>socket"]
    P1["UdpProtocol<br/>remote<br/>player 1"]
    P2["UdpProtocol<br/>remote<br/>player N"]
    S["UdpProtocol<br/>spectator"]
    Network["UDP<br/>network"]

    Backend --> Poll
    Backend --> P1
    Backend --> P2
    Backend --> S
    Poll --> UDP
    Poll --> P1
    Poll --> P2
    Poll --> S
    P1 <--> UDP
    P2 <--> UDP
    S <--> UDP
    UDP <--> Network
```

[`Peer2PeerBackend::OnMsg`](../../src/lib/ggpo/backends/p2p.cpp) identifies the
endpoint that accepts each datagram. The protocol then validates its header magic
and sequence state before interpreting the payload.

## Transport and endpoint model

[`Udp`](../../src/lib/ggpo/network/udp.h) binds a non-blocking IPv4 datagram
socket, sends raw buffers, and drains received datagrams when polled. It does not
implement reliability itself. [`UdpProtocol`](../../src/lib/ggpo/network/udp_proto.h)
adds GGPO-specific sequencing, redundant input history, acknowledgements, quality
measurements, connection state, and two test knobs: `ggpo.network.delay`
(each send held back by roughly 2/3 to 1 times that many milliseconds) and `ggpo.oop.percent` (the share of packets
sent out of order).

A failed receive concerns one datagram, so `Udp` logs it with the native error
and keeps reading; after 16 failures in one poll it leaves the rest for the
next poll (since 1.1.0; earlier versions stopped reading at the first
failure). On Windows the adapter also turns off `SIO_UDP_CONNRESET`, so an
ICMP "port unreachable" for an earlier send (a peer that closed its socket)
no longer fails the next `recvfrom` with `WSAECONNRESET`.

The native E2E test adds a separate authenticated TCP control channel in
[`peer_agent.py`](../../tests/e2e/peer_agent.py). It launches, observes, and
closes the fixture but never carries game inputs or GGPO packets. Endpoint
bootstrap uses a transient, run-scoped
[`DeploymentRendezvous`](../../tests/e2e/rendezvous.py); production peers still
exchange session traffic directly through `Udp`.

Tailscale is CI transport for that qualification suite, not a GGPO runtime
dependency or a production relay/NAT-traversal feature. Applications remain
responsible for providing reachable peer endpoints; Vector War does so with a
lobby and relay server and a path proxy that punches direct paths
([Matchmaking](Matchmaking.md)), without changing this protocol.

## Peer state machine

```mermaid
stateDiagram-v2
    [*] --> Syncing: Synchronize()
    Syncing --> Running: handshake<br/>round trips<br/>complete
    Running --> Running: input, ACK,<br/>quality,<br/>keepalive
    Running --> Disconnected: timeout, local<br/>or remote<br/>disconnect
    Syncing --> Disconnected: explicit<br/>disconnect only
    Disconnected --> [*]
```

The last handshake reply moves the endpoint straight to `Running` and queues
the `Synchronzied` event (spelled as in
[`udp_proto.h`](../../src/lib/ggpo/network/udp_proto.h)); the `Synchronzied`
state in that enum is never entered. The disconnect timeouts are checked only
in `Running`, so a peer that never answers the handshake stays in `Syncing`
until the game disconnects it. Handshake requests carry a random value, which
replies echo; the endpoint's identity is the header's `magic`. The request's
`remote_magic` and `remote_endpoint` fields are in the layout but unused. See
[`OnSyncRequest`](../../src/lib/ggpo/network/udp_proto.cpp) and
[`OnSyncReply`](../../src/lib/ggpo/network/udp_proto.cpp).

## Wire messages

The packed [`UdpMsg`](../../src/lib/ggpo/network/udp_msg.h) union defines the
current protocol:

Every message starts with a 5-byte header: `uint16` magic, `uint16` sequence
number, `uint8` type.

| Type | Message | Purpose | Main fields |
| --- | --- | --- | --- |
| 1 | `SyncRequest` | Establish endpoint identity and validate reachability | random request; remote magic and endpoint index are unused |
| 2 | `SyncReply` | Complete one handshake round trip | echoed random value |
| 3 | `Input` | Carry input history and peer connection status | connection status of every peer, start frame, `disconnect_requested` bit, ACK frame, bit count, input size, compressed bits |
| 4 | `QualityReport` | Measure round-trip time and compare frame advantage | frame advantage, ping timestamp |
| 5 | `QualityReply` | Echo a quality timestamp | pong value |
| 6 | `KeepAlive` | Keep an otherwise idle connection active | no payload |
| 7 | `InputAck` | Confirm the highest processed input frame; sent only by spectators | ACK frame |
| 8 (since 1.1.0) | `AppMessage` | Carry one [application message](API.md#application-messages) | `uint8` channel, `uint16` tag, `uint16` length, then exactly that many data bytes (at most 640) |

The header carries a 16-bit magic value, sequence number, and message type. The
structure is packed and transmitted directly, so layout, integer width, and byte
order are part of the current implicit wire contract.

`AppMessage` is validated like the other types: the fixed prefix must be
present, the length at most 640, and the datagram exactly prefix plus
length. A receiver drops it unless the game enabled messages for that player,
and peers send it only to players the game enabled, because releases before
1.1.0 drop type 8 and some older GGPO builds end the process on an unknown
type.

## Input delivery and acknowledgement

[`UdpProtocol::SendInput`](../../src/lib/ggpo/network/udp_proto.cpp) queues inputs.
[`SendPendingOutput`](../../src/lib/ggpo/network/udp_proto.cpp) encodes the change
between frames into a bit vector, includes recent connection status, and retains
unacknowledged history. [`OnInput`](../../src/lib/ggpo/network/udp_proto.cpp)
decodes frames, ignores duplicates, queues new input events, and processes the
piggybacked acknowledgement. Peers always carry the acknowledgement on an
`Input` message, resent every `RUNNING_RETRY_INTERVAL` even when it holds no new
frames; only a spectator, which sends no input, acknowledges with `InputAck`.

```mermaid
sequenceDiagram
    participant A as Peer A
    participant B as Peer B

    A->>B: Input frames<br/>N..M plus<br/>ACK K
    B->>B: decode unseen<br/>frames
    B-->>A: Input frames<br/>P..Q (maybe<br/>none) plus<br/>ACK M
    alt B is a spectator
        B-->>A: InputAck M
    end
    A->>A: discard<br/>acknowledged<br/>pending<br/>history
```

## Quality and time synchronization

Quality reports estimate ping and exchange local frame advantage in
[`OnQualityReport`](../../src/lib/ggpo/network/udp_proto.cpp). [`TimeSync`](../../src/lib/ggpo/timesync.h)
combines frame-advantage history and input-idle observations to recommend that a
leading client pause. The peer backend emits `GGPO_EVENTCODE_TIMESYNC`; the game
decides how to apply the recommendation.

## Disconnect handling

Each protocol endpoint tracks the last receive time, an interruption-notification
threshold, and a final disconnect timeout. It emits `NetworkInterrupted` and
`Disconnected` from [`OnLoopPoll`](../../src/lib/ggpo/network/udp_proto.cpp)
while running, and `NetworkResumed` from `OnMsg` when a packet arrives after
an interruption. The peer backend maps
these to public [`GGPOEvent`](../../src/include/ggponet.h) notifications and updates
the per-player connect-status frame used by synchronization.

A peer that closes its session says goodbye (since 1.1.0):
`ggpo_close_session` makes every running player endpoint send three `Input`
messages with `disconnect_requested` set, each with its own sequence number,
and nothing more afterwards. The receiver already treats that bit as "the
peer left" and disconnects it at once, so this needs no new message type and
older GGPO peers, the original included, understand it. Three copies cover a
lost datagram; if all three are lost, the disconnect timeout still applies.

## Security boundary

The current protocol has no encryption, authentication, replay protection, relay,
or NAT traversal (Vector War layers relay and hole punching around it in the
application; see [Matchmaking](Matchmaking.md)). It accepts application-provided IPv4 endpoints and exchanges
packed native structures over UDP. A production integration should treat remote
packets as untrusted and assess length validation, endian assumptions, structure
layout, denial-of-service limits, and protocol versioning before Internet exposure.
