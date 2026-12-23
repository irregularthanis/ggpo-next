"""Lobby logic: group 2-4 players and hand each a relay session.

Players who send the same lobby code and group size are grouped first come,
first served; an empty code is the public queue for that size. When a group is
full the relay allocates one port per player and every member receives a
``MATCH`` naming its player number, the session token, and every player's
relay port and platform.

After ``MATCH``, version-3 clients send ``PEERS_REQUEST`` from the same
socket to learn every member's hole-punching candidates: the public address the
request arrived from, and the private LAN address the client reported. Only
members holding a live session's token are answered, and the reply is the
request's size.

A waiting player is dropped by ``LEAVE`` or when it has not re-sent ``JOIN``
for ``WAITING_EXPIRY_S`` (clients re-send every 500 ms, every second while
rate limited; a limited ``JOIN`` still counts), and only members seen within
that time are matched. A ``JOIN`` that arrives after its own ``LEAVE`` is
ignored for that long, so a reordered datagram cannot queue the player again.

A group that fills while every relay port is taken keeps waiting: the
sender of the completing ``JOIN`` gets ``ERROR_RELAY_BUSY`` and the next
``JOIN`` tries again.

Requests are rate limited per client (IP and port) and per IP, so players
behind one carrier-grade NAT can queue together. The bucket table is capped,
a ``PEERS_REQUEST`` gets a bucket only for a live session, and expiry runs at
most once per ``SWEEP_INTERVAL_S``, so one packet costs the same however many
sources the server has seen.

``Matchmaker.handle`` is pure apart from its own state and the relay pool: it
takes one datagram, its source address and the current time, and returns the
datagrams to send. ``server.py`` only moves bytes.
"""

from collections import OrderedDict
from dataclasses import dataclass

from . import protocol

WAITING_EXPIRY_S = 2.0          # 4 missed re-sends; was 10 s before 1.1.0
SWEEP_INTERVAL_S = 1.0
MATCH_RESEND_S = 60.0
MAX_WAITING = 1000
RATE_PER_SECOND = 10.0          # per client (IP and port)
RATE_BURST = 20.0
IP_RATE_PER_SECOND = 200.0      # per IP: about 100 waiting players behind one NAT
IP_RATE_BURST = 400.0
BUCKET_IDLE_S = 10.0
MAX_SOURCES = 65536             # client buckets; new sources are dropped when full


@dataclass
class _Client:
    nonce: int
    platform: int
    last_seen: float


@dataclass
class _Candidates:
    public: list                     # player - 1 -> (ip, port) or None
    lan: list


@dataclass
class _Assignment:
    nonce: int
    reply: bytes
    expires: float


class _TokenBucket:
    def __init__(self, now, rate, burst):
        self.rate = rate
        self.burst = burst
        self.tokens = burst
        self.updated = now

    def take(self, now):
        self.tokens = min(self.burst, self.tokens + (now - self.updated) * self.rate)
        self.updated = now
        if self.tokens < 1.0:
            return False
        self.tokens -= 1.0
        return True


class Matchmaker:
    """Groups players by (lobby code, group size) and allocates relay sessions."""

    def __init__(self, relay):
        self._relay = relay
        self._groups = {}               # (lobby, size) -> OrderedDict(address -> _Client)
        self._member_of = {}            # address -> (lobby, size)
        self._assigned = {}             # address -> _Assignment
        self._buckets = {}              # (ip, port) -> _TokenBucket
        self._ip_buckets = {}           # ip -> _TokenBucket
        self._candidates = {}           # session token -> _Candidates
        self._left = {}                 # address -> (nonce, until) after a LEAVE
        self._swept = None

    @property
    def waiting_count(self):
        return len(self._member_of)

    @property
    def source_count(self):
        return len(self._buckets)

    def handle(self, data, address, now):
        """Return ``[(bytes, address), ...]`` to send in response."""
        if self._swept is None or now - self._swept >= SWEEP_INTERVAL_S:
            self._expire(now)
            self._swept = now
        try:
            version, message_type = protocol.peek_header(data)
        except protocol.ProtocolError:
            return []
        if (message_type == protocol.LEAVE and version == protocol.VERSION
                and len(data) == protocol.LEAVE_SIZE):
            return self._withdraw(data, address, now)
        if (message_type == protocol.PEERS_REQUEST and version == protocol.PEERS_VERSION
                and len(data) == protocol.PEERS_SIZE):
            return self._peers(data, address, now)
        # Only a full-size JOIN earns a reply, so no reply can exceed its request.
        if message_type != protocol.JOIN or len(data) != protocol.JOIN_SIZE:
            return []
        if version != protocol.VERSION:
            # Rate limited too, so the server cannot reflect a flood.
            if not self._admit(address, now):
                return []
            nonce = int.from_bytes(data[8:16], "little")
            return [(protocol.encode(protocol.Error(nonce, protocol.ERROR_VERSION_MISMATCH)), address)]
        try:
            join = protocol.decode(data)
        except protocol.ProtocolError:
            return []

        left = self._left.get(address)
        if left is not None and left[0] == join.nonce and now <= left[1]:
            return []                               # Sent before its own LEAVE.

        admitted = self._admit(address, now)
        if admitted is None:
            return []                               # Bucket table full.
        if not admitted:
            # Still alive: a limited client re-sends only once a second.
            waiting = self._waiting_client(address)
            if waiting is not None and waiting.nonce == join.nonce:
                waiting.last_seen = now
            return [(protocol.encode(protocol.Error(join.nonce, protocol.ERROR_RATE_LIMITED)), address)]

        assignment = self._assigned.get(address)
        if assignment is not None:
            if assignment.nonce == join.nonce:
                return [(assignment.reply, address)]  # The client missed its MATCH.
            del self._assigned[address]             # A restarted client: queue it again.

        key = (join.lobby, join.group_size)
        if self._member_of.get(address) not in (None, key):
            self._leave(address)                    # Changed lobby or group size.
        group = self._groups.get(key)
        client = group.get(address) if group is not None else None
        if client is not None and client.nonce == join.nonce:
            client.last_seen = now
        else:
            if client is None and len(self._member_of) >= MAX_WAITING:
                return [(protocol.encode(protocol.Error(join.nonce, protocol.ERROR_SERVER_FULL)), address)]
            if group is None:
                group = self._groups[key] = OrderedDict()  # Only for a member.
            group.pop(address, None)
            group[address] = _Client(join.nonce, join.platform, now)
            self._member_of[address] = key

        if len(group) >= join.group_size:
            # Only members seen within the expiry are matched, even between sweeps.
            for stale in [a for a, c in group.items() if now - c.last_seen > WAITING_EXPIRY_S]:
                self._leave(stale)
        if len(group) < join.group_size:
            # Counted like matching: only members seen within the expiry
            # (before audit pass 4, stale ones too until the next sweep).
            fresh = sum(1 for c in group.values() if now - c.last_seen <= WAITING_EXPIRY_S)
            return [(protocol.encode(protocol.Waiting(join.nonce, fresh, join.group_size)), address)]
        return self._start(key, group, now, address, join.nonce)

    def _waiting_client(self, address):
        key = self._member_of.get(address)
        return self._groups[key][address] if key is not None else None

    def _admit(self, address, now):
        """Take a token from the client's and its IP's buckets: True, False
        when either is empty, or None when the table is full."""
        client = self._buckets.get(address)
        if client is None:
            if len(self._buckets) >= MAX_SOURCES:
                return None
            client = self._buckets[address] = _TokenBucket(now, RATE_PER_SECOND, RATE_BURST)
        ip = self._ip_buckets.get(address[0])
        if ip is None:
            ip = self._ip_buckets[address[0]] = _TokenBucket(now, IP_RATE_PER_SECOND, IP_RATE_BURST)
        return client.take(now) and ip.take(now)

    def _withdraw(self, data, address, now):
        try:
            leave = protocol.decode(data)
        except protocol.ProtocolError:
            return []
        withdrew = False
        key = self._member_of.get(address)
        if key is not None and self._groups[key][address].nonce == leave.nonce:
            self._leave(address)
            withdrew = True
        assignment = self._assigned.get(address)
        if assignment is not None and assignment.nonce == leave.nonce:
            del self._assigned[address]
            withdrew = True
        if withdrew:
            # Remembered only for a real withdrawal, so a spoofed LEAVE
            # cannot grow the table.
            self._left[address] = (leave.nonce, now + WAITING_EXPIRY_S)
        return []                                   # Never answered.

    def _start(self, key, group, now, sender, nonce):
        members = list(group.items())[:key[1]]
        session = self._relay.allocate(len(members), now)
        if session is None:
            # No relay ports: the group keeps waiting and the next JOIN tries
            # again. Only the sender is told, so one datagram gets one reply.
            return [(protocol.encode(protocol.Error(nonce, protocol.ERROR_RELAY_BUSY)), sender)]
        platforms = tuple(client.platform for _, client in members)
        self._candidates[session.token] = _Candidates([None] * len(members), [None] * len(members))
        replies = []
        for player, (address, client) in enumerate(members, start=1):
            self._leave(address)
            reply = protocol.encode(protocol.Match(
                client.nonce, session.token, player, session.ports, platforms))
            self._assigned[address] = _Assignment(client.nonce, reply, now + MATCH_RESEND_S)
            replies.append((reply, address))
        return replies

    def _peers(self, data, address, now):
        try:
            request = protocol.decode(data)
        except protocol.ProtocolError:
            return []
        session = self._relay.session(request.token)
        candidates = self._candidates.get(request.token)
        # Unknown tokens and out-of-range players get no reply: no oracle,
        # and no bucket, so spoofed requests cannot fill the table.
        if session is None or candidates is None or request.player > session.player_count:
            return []
        if not self._admit(address, now):
            return []
        index = request.player - 1
        candidates.public[index] = (address[0], address[1])
        lan_ip, lan_port = request.lan
        private = lan_port != 0 and protocol.is_private_lan(lan_ip)
        # Only RFC 1918 LAN addresses are passed on, so a member cannot point
        # the others' probes at an arbitrary host.
        candidates.lan[index] = (lan_ip, lan_port) if private else None
        none = protocol.NO_CANDIDATE
        reply = protocol.Peers(
            request.token,
            tuple(c or none for c in candidates.public),
            tuple(c or none for c in candidates.lan))
        return [(protocol.encode(reply), address)]

    def _leave(self, address):
        key = self._member_of.pop(address, None)
        if key is None:
            return
        group = self._groups.get(key)
        if group is not None:
            group.pop(address, None)
            if not group:
                del self._groups[key]

    def _expire(self, now):
        stale = [address for key, group in self._groups.items()
                 for address, client in group.items() if now - client.last_seen > WAITING_EXPIRY_S]
        for address in stale:
            self._leave(address)
        for address in [a for a, s in self._assigned.items() if now > s.expires]:
            del self._assigned[address]
        for address in [a for a, (_, until) in self._left.items() if now > until]:
            del self._left[address]
        for table in (self._buckets, self._ip_buckets):
            for source in [s for s, b in table.items() if now - b.updated > BUCKET_IDLE_S]:
                del table[source]
        # Candidates live exactly as long as their relay session.
        for token in [t for t in self._candidates if self._relay.session(t) is None]:
            del self._candidates[token]
