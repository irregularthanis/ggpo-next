"""Lobby rules, expiry, limits and abuse resistance, without sockets."""

import unittest

from matchmaking import matchmaker as mm
from matchmaking import protocol as p
from matchmaking.relay import RelayPool

A = ("198.51.100.10", 40001)
B = ("203.0.113.20", 50002)
C = ("192.0.2.30", 60003)
D = ("192.0.2.40", 60004)


def join(nonce, size=2, lobby="", platform=p.PLATFORM_LINUX):
    return p.encode(p.Join(nonce, platform, size, lobby))


class Lobby(unittest.TestCase):
    def setUp(self):
        self.relay = RelayPool(range(7101, 7121), tokens=lambda: 0xABCD)
        self.m = mm.Matchmaker(self.relay)

    def send(self, data, address, now=0.0):
        return {to: p.decode(reply) for reply, to in self.m.handle(data, address, now)}

    def test_first_client_waits_with_progress(self):
        self.assertEqual(self.send(join(1, 4), A), {A: p.Waiting(1, 1, 4)})
        self.assertEqual(self.send(join(2, 4), B), {B: p.Waiting(2, 2, 4)})

    def test_two_players_get_relay_ports_numbers_and_platforms(self):
        self.send(join(1, platform=p.PLATFORM_WINDOWS), A)
        replies = self.send(join(2, platform=p.PLATFORM_ANDROID), B)
        self.assertEqual(replies[A], p.Match(1, 0xABCD, 1, (7101, 7102), (1, 3)))
        self.assertEqual(replies[B], p.Match(2, 0xABCD, 2, (7101, 7102), (1, 3)))
        self.assertEqual(self.m.waiting_count, 0)

    def test_four_player_group_numbers_in_join_order(self):
        for nonce, address in enumerate((A, B, C), start=1):
            self.send(join(nonce, 4), address)
        replies = self.send(join(4, 4), D)
        self.assertEqual([replies[a].player for a in (A, B, C, D)], [1, 2, 3, 4])
        self.assertTrue(all(r.relay_ports == (7101, 7102, 7103, 7104) for r in replies.values()))

    def test_platform_ids_pass_through_unchanged(self):
        # The server copies platform bytes; macOS (4) and IDs it has never
        # heard of reach every member as sent.
        platforms = (p.PLATFORM_WINDOWS, p.PLATFORM_LINUX, p.PLATFORM_MACOS, 9)
        for nonce, (address, platform) in enumerate(zip((A, B, C), platforms), start=1):
            self.send(join(nonce, 4, platform=platform), address)
        replies = self.send(join(4, 4, platform=platforms[3]), D)
        self.assertTrue(all(r.platforms == platforms for r in replies.values()))

    def test_lobby_codes_and_sizes_keep_groups_apart(self):
        self.send(join(1, 2, "K7Q2"), A)
        self.assertEqual(self.send(join(2, 2), B), {B: p.Waiting(2, 1, 2)})       # public queue
        self.assertEqual(self.send(join(3, 3, "K7Q2"), C), {C: p.Waiting(3, 1, 3)})  # other size
        replies = self.send(join(4, 2, "k7q2"), D)                                  # same code
        self.assertEqual(set(replies), {A, D})

    def test_changing_lobby_leaves_the_old_group(self):
        self.send(join(1, 2, "ONE"), A)
        self.send(join(1, 2, "TWO"), A)
        self.assertEqual(self.send(join(2, 2, "ONE"), B), {B: p.Waiting(2, 1, 2)})

    def test_lost_match_is_resent_identically(self):
        self.send(join(1), A)
        first = {to: raw for raw, to in self.m.handle(join(2), B, 0.0)}
        self.assertEqual(self.m.handle(join(1), A, 1.0), [(first[A], A)])

    def test_restarted_client_with_new_nonce_rejoins(self):
        self.send(join(1), A)
        self.send(join(2), B)
        self.assertEqual(self.send(join(9), A, now=2.0), {A: p.Waiting(9, 1, 2)})

    def test_rejoining_does_not_group_a_client_with_itself(self):
        self.send(join(1), A)
        self.assertEqual(self.send(join(1), A, now=1.0), {A: p.Waiting(1, 1, 2)})

    def test_no_relay_ports_reports_server_full_and_keeps_waiting(self):
        m = mm.Matchmaker(RelayPool(range(7101, 7102)))
        m.handle(join(1), A, 0.0)
        replies = {to: p.decode(r) for r, to in m.handle(join(2), B, 0.0)}
        # Changed in audit pass 4 (D36): relay busy, to the sender only;
        # 1.1.0 clients ended matchmaking on the SERVER_FULL sent to all.
        self.assertEqual(replies, {B: p.Error(2, p.ERROR_RELAY_BUSY)})
        self.assertEqual(m.waiting_count, 2)


class FourthAudit(unittest.TestCase):
    """Audit pass 4: S1, S3, S5 and S6, each failing before its fix."""

    def setUp(self):
        self.m = mm.Matchmaker(RelayPool(range(7101, 7121), tokens=lambda: 0xABCD))

    def send(self, data, address, now):
        return [p.decode(r) for r, _ in self.m.handle(data, address, now)]

    def test_a_rate_limited_join_keeps_the_player_waiting(self):
        # S1: a limited client re-sends once a second and every JOIN may be
        # limited; it must not expire while it keeps sending.
        self.send(join(1, 4), A, 0.0)
        for _ in range(int(mm.RATE_BURST)):
            self.send(join(1, 4), A, 0.0)               # empties A's bucket
        bucket = self.m._buckets[A]
        for t in (1.0, 2.0, 3.0, 4.0):
            bucket.tokens, bucket.updated = 0.0, t      # still limited
            self.assertEqual(self.send(join(1, 4), A, t), [p.Error(1, p.ERROR_RATE_LIMITED)])
        self.m._expire(4.5)
        self.assertEqual(self.m.waiting_count, 1)

    def test_a_full_server_leaves_no_empty_group(self):
        # S3: setdefault created a group before the full check.
        original = mm.MAX_WAITING
        mm.MAX_WAITING = 1
        try:
            self.send(join(1, 4), A, 0.0)
            for i in range(50):
                self.send(join(10 + i, 2, f"L{i}"), (f"192.0.2.{i}", 9), 0.0)
            self.assertEqual(len(self.m._groups), 1)
        finally:
            mm.MAX_WAITING = original

    def test_relay_busy_keeps_the_group_and_retries(self):
        # S5: the group waits and the next JOIN matches once ports free up.
        m = mm.Matchmaker(RelayPool(range(7101, 7103), tokens=lambda: 0xABCD))
        m.handle(join(1), A, 0.0)
        m.handle(join(2), B, 0.0)                       # takes both ports
        m.handle(join(3), C, 0.0)
        self.assertEqual([p.decode(r) for r, _ in m.handle(join(4), D, 0.0)],
                         [p.Error(4, p.ERROR_RELAY_BUSY)])
        self.assertEqual(m.waiting_count, 2)

    def test_waiting_counts_only_fresh_members(self):
        # S9: between sweeps a stale member was still counted in WAITING.
        self.send(join(1, 4), A, 0.0)
        self.send(join(2, 4), B, 2.0)                   # sweeps; A is not yet stale
        self.assertEqual(self.send(join(3, 4), C, 2.5), [p.Waiting(3, 2, 4)])

    def test_a_join_reordered_after_its_leave_is_ignored(self):
        # S6: the LEAVE overtook the last JOIN.
        self.send(join(1), A, 0.0)
        self.send(p.encode(p.Leave(1)), A, 0.5)
        self.assertEqual(self.send(join(1), A, 0.6), [])
        self.assertEqual(self.m.waiting_count, 0)
        self.assertEqual(self.send(join(2), B, 0.7), [p.Waiting(2, 1, 2)])
        # Remembered for WAITING_EXPIRY_S only, and only for a real withdrawal.
        self.m._expire(0.5 + mm.WAITING_EXPIRY_S + 0.1)
        self.assertEqual(self.m._left, {})
        self.send(p.encode(p.Leave(77)), C, 5.0)
        self.assertEqual(self.m._left, {})


class Expiry(unittest.TestCase):
    def setUp(self):
        self.m = mm.Matchmaker(RelayPool(range(7101, 7121)))

    def test_idle_waiting_client_is_forgotten(self):
        self.m.handle(join(1), A, 0.0)
        replies = self.m.handle(join(2), B, mm.WAITING_EXPIRY_S + 0.1)
        self.assertEqual([p.decode(r) for r, _ in replies], [p.Waiting(2, 1, 2)])

    def test_refreshed_waiting_client_stays(self):
        for t in range(0, 30, 2):
            self.m.handle(join(1), A, float(t))
        self.assertEqual(len(self.m.handle(join(2), B, 30.0)), 2)


class Leaving(unittest.TestCase):
    """Since 1.1.0: a player who cancels or crashes is not matched."""

    def setUp(self):
        self.m = mm.Matchmaker(RelayPool(range(7101, 7121)))

    def test_leave_withdraws_a_waiting_player(self):
        self.m.handle(join(1), A, 0.0)
        self.assertEqual(self.m.handle(p.encode(p.Leave(1)), A, 0.2), [])
        self.assertEqual(self.m.waiting_count, 0)
        replies = self.m.handle(join(2), B, 0.4)
        self.assertEqual([p.decode(r) for r, _ in replies], [p.Waiting(2, 1, 2)])

    def test_leave_needs_the_join_nonce_and_address(self):
        self.m.handle(join(1), A, 0.0)
        self.m.handle(p.encode(p.Leave(99)), A, 0.1)
        self.m.handle(p.encode(p.Leave(1)), B, 0.1)
        self.assertEqual(self.m.waiting_count, 1)

    def test_leave_after_match_stops_the_match_resend(self):
        self.m.handle(join(1), A, 0.0)
        self.m.handle(join(2), B, 0.0)
        self.m.handle(p.encode(p.Leave(1)), A, 0.5)
        # Changed in audit pass 4 (D36): a JOIN with the left nonce is now
        # ignored for WAITING_EXPIRY_S instead of queued again; no MATCH
        # resend either way.
        self.assertEqual(self.m.handle(join(1), A, 0.6), [])
        replies = self.m.handle(join(3), A, 0.7)
        self.assertEqual([p.decode(r) for r, _ in replies], [p.Waiting(3, 1, 2)])

    def test_player_silent_for_two_seconds_is_not_matched(self):
        # The audit's case: A joined and stopped; B arrives later.
        self.m.handle(join(1), A, 0.0)
        replies = self.m.handle(join(2), B, 2.1)
        self.assertEqual([p.decode(r) for r, _ in replies], [p.Waiting(2, 1, 2)])

    def test_stale_member_is_not_matched_between_sweeps(self):
        self.m.handle(join(1), A, 0.0)
        self.m.handle(join(3, lobby="OTHER"), C, 1.5)  # sweeps; A still fresh
        replies = self.m.handle(join(2), B, 2.4)       # no sweep yet; A is stale
        self.assertEqual([p.decode(r) for r, _ in replies], [p.Waiting(2, 1, 2)])

    def test_expiry_allows_three_missed_resends(self):
        self.assertGreater(mm.WAITING_EXPIRY_S, 3 * 0.5)
        self.assertLessEqual(mm.WAITING_EXPIRY_S, 2.0)


class SharedAddress(unittest.TestCase):
    """Since 1.1.0: players behind one public IP (CGNAT) queue together."""

    def setUp(self):
        self.m = mm.Matchmaker(RelayPool(range(7101, 7121)))

    def test_twenty_clients_on_one_ip_all_keep_waiting(self):
        clients = [("100.64.0.1", 40000 + i) for i in range(20)]
        limited = 0
        for tick in range(60):                       # 30 s, a JOIN every 500 ms each
            for i, address in enumerate(clients):
                for reply, _ in self.m.handle(join(i + 1, lobby=f"L{i}"), address, tick * 0.5):
                    limited += p.decode(reply) == p.Error(i + 1, p.ERROR_RATE_LIMITED)
        self.assertEqual(limited, 0)
        self.assertEqual(self.m.waiting_count, 20)

    def test_one_ip_as_a_whole_is_capped(self):
        replies = [p.decode(r) for port in range(int(mm.IP_RATE_BURST) + 20)
                   for r, _ in self.m.handle(join(port + 1, 4, lobby="CAP"), ("100.64.0.2", 1024 + port), 0.0)]
        self.assertTrue(any(r.__class__ is p.Error and r.code == p.ERROR_RATE_LIMITED for r in replies))

    def test_one_noisy_client_does_not_starve_its_neighbour(self):
        noisy, quiet = ("100.64.0.3", 1), ("100.64.0.3", 2)
        for _ in range(100):
            self.m.handle(join(1, 4), noisy, 0.0)
        self.assertEqual(p.decode(self.m.handle(join(2, 4), quiet, 0.0)[0][0]), p.Waiting(2, 2, 4))


class FloodCost(unittest.TestCase):
    """Since 1.1.0: one packet costs the same however many sources exist."""

    def setUp(self):
        self.relay = RelayPool(range(7101, 7121), tokens=lambda: 0xABCD)
        self.m = mm.Matchmaker(self.relay)

    def test_spoofed_peers_requests_create_no_buckets(self):
        bogus = p.encode(p.PeersRequest(0x1234, 1))
        for i in range(1000):
            self.assertEqual(self.m.handle(bogus, (f"10.{i // 250}.{i % 250}.1", 7000), 0.0), [])
        self.assertEqual(self.m.source_count, 0)

    def test_expiry_runs_at_most_once_per_interval(self):
        calls = []
        original = self.m._expire
        self.m._expire = lambda now: (calls.append(now), original(now))
        for i in range(500):
            self.m.handle(join(i + 1, 4), (f"192.0.2.{i % 250}", 7000 + i), 0.5 * i / 500)
        self.assertEqual(len(calls), 1)
        self.m.handle(join(9999, 4), A, mm.SWEEP_INTERVAL_S)
        self.assertEqual(len(calls), 2)

    def test_source_table_is_capped(self):
        original = mm.MAX_SOURCES
        mm.MAX_SOURCES = 3
        try:
            for i in range(3):
                self.assertTrue(self.m.handle(join(i + 1, 4), (f"192.0.2.{i}", 1), 0.0))
            self.assertEqual(self.m.handle(join(9, 4), ("192.0.2.9", 1), 0.0), [])
            self.assertEqual(self.m.source_count, 3)
            # Idle buckets expire, and new sources are served again.
            self.assertTrue(self.m.handle(join(9, 4), ("192.0.2.9", 1), mm.BUCKET_IDLE_S + 1))
        finally:
            mm.MAX_SOURCES = original

    def test_version_mismatch_replies_are_rate_limited(self):
        data = bytearray(join(42))
        data[4] = 9
        replies = sum(len(self.m.handle(bytes(data), A, 0.0)) for _ in range(int(mm.RATE_BURST) + 10))
        self.assertEqual(replies, int(mm.RATE_BURST))


class Abuse(unittest.TestCase):
    def setUp(self):
        self.m = mm.Matchmaker(RelayPool(range(7101, 7121)))

    def test_non_join_and_garbage_get_no_reply(self):
        for data in (b"", b"hello", p.encode(p.Hello(1, 1)), p.encode(p.Bind(1, 1)),
                     p.encode(p.Waiting(1, 1, 2)), join(1)[:-1], join(1) + b"\x00"):
            with self.subTest(data=data):
                self.assertEqual(self.m.handle(data, A, 0.0), [])

    def test_other_version_gets_version_error_no_larger_than_request(self):
        data = bytearray(join(42))
        data[4] = 9
        replies = self.m.handle(bytes(data), A, 0.0)
        self.assertEqual([p.decode(r) for r, _ in replies], [p.Error(42, p.ERROR_VERSION_MISMATCH)])
        self.assertLessEqual(len(replies[0][0]), len(data))

    def test_rate_limit_per_source_ip(self):
        results = [p.decode(self.m.handle(join(1, 4), A, 0.0)[0][0]) for _ in range(int(mm.RATE_BURST) + 5)]
        self.assertIn(p.Error(1, p.ERROR_RATE_LIMITED), results)
        self.assertNotIn(p.Error(1, p.ERROR_RATE_LIMITED), results[:int(mm.RATE_BURST)])
        self.assertEqual(p.decode(self.m.handle(join(1, 4), A, 1.0)[0][0]), p.Waiting(1, 1, 4))

    def test_waiting_queue_is_capped(self):
        original = mm.MAX_WAITING
        mm.MAX_WAITING = 2
        try:
            self.m.handle(join(1, 4), ("192.0.2.1", 1), 0.0)
            self.m.handle(join(2, 4), ("192.0.2.2", 1), 0.0)
            replies = self.m.handle(join(3, 4), ("192.0.2.3", 1), 0.0)
            self.assertEqual([p.decode(r) for r, _ in replies], [p.Error(3, p.ERROR_SERVER_FULL)])
        finally:
            mm.MAX_WAITING = original

    def test_every_reply_is_no_larger_than_its_request(self):
        for i in range(8):
            request = join(i + 1, 4)
            for reply, _ in self.m.handle(request, (f"192.0.2.{i}", 7000 + i), float(i)):
                self.assertLessEqual(len(reply), len(request))


if __name__ == "__main__":
    unittest.main()


class HolePunchingCandidates(unittest.TestCase):
    """Version 3: every member learns the others' public and LAN candidates."""

    def setUp(self):
        self.relay = RelayPool(range(7101, 7121), tokens=lambda: 0xABCD)
        self.m = mm.Matchmaker(self.relay)
        self.m.handle(join(1), A, 0.0)
        self.m.handle(join(2), B, 0.0)

    def ask(self, player, address, lan=p.NO_CANDIDATE, token=0xABCD, now=1.0):
        replies = self.m.handle(p.encode(p.PeersRequest(token, player, lan)), address, now)
        return [p.decode(raw) for raw, to in replies if to == address]

    def test_each_member_learns_the_others_candidates(self):
        first = self.ask(1, A, ("192.168.1.10", 7000))
        self.assertEqual(first, [p.Peers(0xABCD, (A, p.NO_CANDIDATE),
                                         (("192.168.1.10", 7000), p.NO_CANDIDATE))])
        second = self.ask(2, B, ("10.0.0.7", 7001))
        self.assertEqual(second, [p.Peers(0xABCD, (A, B),
                                          (("192.168.1.10", 7000), ("10.0.0.7", 7001)))])

    def test_public_candidate_is_the_observed_source_address(self):
        moved = ("198.51.100.10", 45555)              # e.g. a NAT rebinding
        reply = self.ask(1, moved)[0]
        self.assertEqual(reply.public[0], moved)

    def test_non_private_lan_addresses_are_dropped(self):
        for lan in (("8.8.8.8", 53), ("100.64.1.1", 7000), ("127.0.0.1", 7000)):
            with self.subTest(lan=lan):
                self.assertEqual(self.ask(1, A, lan)[0].lan[0], p.NO_CANDIDATE)

    def test_unknown_token_or_player_gets_no_reply(self):
        self.assertEqual(self.ask(1, A, token=0x1234), [])
        self.assertEqual(self.ask(3, C), [])

    def test_candidates_end_with_the_relay_session(self):
        self.assertTrue(self.ask(1, A))
        self.relay.expire(1000.0)
        self.assertEqual(self.ask(1, A, now=1000.0), [])

    def test_replies_are_request_sized_and_rate_limited(self):
        request = p.encode(p.PeersRequest(0xABCD, 1))
        answered = 0
        for _ in range(int(mm.RATE_BURST) + 5):
            replies = self.m.handle(request, A, 2.0)
            for raw, _ in replies:
                self.assertEqual(len(raw), len(request))
            answered += len(replies)
        self.assertLessEqual(answered, int(mm.RATE_BURST))

    def test_version_two_peers_request_is_ignored(self):
        data = bytearray(p.encode(p.PeersRequest(0xABCD, 1)))
        data[4] = p.VERSION
        self.assertEqual(self.m.handle(bytes(data), A, 1.0), [])
