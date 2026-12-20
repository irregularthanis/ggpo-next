"""The loopback tests' matchmaking server starts on free ports and is listening.

Regression for the macOS Intel failure on #58 (job 156084241181): the
3-player round of vectorwar_matchmaking_loopback failed with "matchmaking
server unreachable" after the harness slept 0.5 s on unchecked relay ports.
Run with: python3 -m unittest discover -s tests/vectorwar -p 'test_matchmaking_server.py'
GGPO_MATCHMAKING_SERVICES names services/matchmaking (default: from the repository).
"""

import io
import os
import pathlib
import socket
import sys
import unittest
from contextlib import redirect_stdout
from unittest import mock

HERE = pathlib.Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import matchmaking_server as m  # noqa: E402

SERVICES = pathlib.Path(os.environ.get("GGPO_MATCHMAKING_SERVICES",
                                       HERE.parents[1] / "services" / "matchmaking"))


def bound_by_someone(port):
    s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    try:
        s.bind(("127.0.0.1", port))
        return False
    except OSError:
        return True
    finally:
        s.close()


class ReservePorts(unittest.TestCase):
    def test_contiguous_free_block_and_separate_lobby(self):
        lobby, first = m.reserve_ports(4)
        block = range(first, first + 4)
        self.assertNotIn(lobby, block)
        for port in [lobby, *block]:
            self.assertFalse(bound_by_someone(port), port)

    def test_block_with_a_taken_neighbour_is_skipped(self):
        real_bind = m._bind
        calls = {"n": 0}

        def flaky_bind(port):
            calls["n"] += 1
            if calls["n"] == 2:  # the first block's second relay port
                raise OSError("address already in use")
            return real_bind(port)

        with mock.patch.object(m, "_bind", flaky_bind):
            lobby, first = m.reserve_ports(3)
        self.assertGreater(calls["n"], 4)  # it tried a second block
        self.assertNotIn(lobby, range(first, first + 3))


class RunningServer(unittest.TestCase):
    def test_real_server_is_listening_on_every_port(self):
        with m.running_server(SERVICES, 3) as server:
            self.assertIn(m.READY_LINE, server.output())
            self.assertIn(f"3 relay ports", server.output())
            for port in [server.port, *server.relay_ports]:
                self.assertTrue(bound_by_someone(port), port)
        self.assertIsNotNone(server.process.poll())  # stopped on exit

    def test_taken_relay_port_restarts_on_new_ports(self):
        # What the old harness could hit: a relay port already held by
        # another test. The server exits; the helper starts it again.
        squatter = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        squatter.bind(("127.0.0.1", 0))
        taken = squatter.getsockname()[1]
        answers = iter([(m.reserve_ports(1)[0], taken - 1)])

        def reserve(count):
            return next(answers, None) or m.reserve_ports(count)

        try:
            out = io.StringIO()
            with redirect_stdout(out), m.running_server(SERVICES, 2, reserve=reserve) as server:
                self.assertNotIn(taken, server.relay_ports)
                self.assertTrue(bound_by_someone(server.port))
            self.assertIn("started on attempt 2", out.getvalue())
        finally:
            squatter.close()

    def test_silent_server_fails_with_its_output(self):
        def command(services, lobby, first, count):
            return [sys.executable, "-c", "import time; print('booting', flush=True); time.sleep(30)"]
        with self.assertRaises(m.ServerStartError) as caught:
            with m.running_server(SERVICES, 2, timeout=1, command=command):
                self.fail("must not yield")
        self.assertIn("not listening after 1 s", str(caught.exception))
        self.assertIn("booting", str(caught.exception))

    def test_server_that_always_exits_reports_every_attempt(self):
        def command(services, lobby, first, count):
            return [sys.executable, "-c", f"print('cannot bind {first}'); raise SystemExit(1)"]
        with self.assertRaises(m.ServerStartError) as caught:
            with m.running_server(SERVICES, 2, command=command):
                self.fail("must not yield")
        message = str(caught.exception)
        self.assertEqual(message.count("exited:"), m.ATTEMPTS)
        self.assertIn("cannot bind", message)


if __name__ == "__main__":
    unittest.main()
