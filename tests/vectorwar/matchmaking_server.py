"""Start the real matchmaking server for a loopback test, and know it is listening.

The loopback tests used to pick ports with one free-port lookup each, then hand
the server a relay range starting at the lowest of them: only the first port of
that range had been checked, so another test running alongside could already
hold the next one. They then slept 0.5 s and hoped the server was up, with its
output in a pipe nobody read. On a slow or busy runner a player could ask an
absent server and fail with "matchmaking server unreachable", with nothing to
say why.

`running_server` instead:
- reserves a lobby port and a contiguous block of relay ports, each bound once
  to check it is free;
- starts the server with its output in a file and waits for its "lobby on"
  line, which it logs only after binding the lobby and every relay port;
- if the server exits first (a port taken in between), starts it again on new
  ports, up to three times;
- otherwise fails with the server's own output.
"""

import contextlib
import os
import socket
import subprocess
import sys
import tempfile
import time
from pathlib import Path

READY_LINE = "lobby on "
START_TIMEOUT_S = 20
ATTEMPTS = 3


class ServerStartError(RuntimeError):
    pass


def _bind(port):
    s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    try:
        s.bind(("127.0.0.1", port))
    except OSError:
        s.close()
        raise
    return s


def reserve_ports(relay_count, tries=50):
    """(lobby port, first relay port): every port was free a moment ago."""
    for _ in range(tries):
        held = []
        try:
            held.append(_bind(0))
            first = held[0].getsockname()[1]
            if first + relay_count > 65535:
                continue
            for port in range(first + 1, first + relay_count):
                held.append(_bind(port))
            held.append(_bind(0))
            return held[-1].getsockname()[1], first
        except OSError:
            continue  # a neighbour is taken: try another block
        finally:
            for s in held:
                s.close()
    raise ServerStartError(f"no block of {relay_count} free relay ports after {tries} tries")


class Server:
    def __init__(self, process, log, lobby_port, first_relay, relay_count):
        self.process = process
        self.log = log
        self.port = lobby_port
        self.relay_ports = range(first_relay, first_relay + relay_count)

    def output(self):
        try:
            return self.log.read_text(encoding="utf-8", errors="replace")
        except OSError:
            return ""


def _command(services, lobby_port, first, count):
    return [sys.executable, "-m", "matchmaking", "--host", "127.0.0.1",
            "--port", str(lobby_port), "--relay-ports", f"{first}-{first + count - 1}"]


def _start(command, cwd, log, timeout, clock, sleep):
    """Start once; return the process when ready, or None if it exited first."""
    with log.open("w", encoding="utf-8") as handle:
        process = subprocess.Popen(command, cwd=cwd, stdout=handle, stderr=subprocess.STDOUT,
                                   text=True, env=dict(os.environ, PYTHONUNBUFFERED="1"))
    end = clock() + timeout
    while clock() < end:
        if READY_LINE in log.read_text(encoding="utf-8", errors="replace"):
            return process
        if process.poll() is not None:
            return None
        sleep(0.05)
    process.kill()
    process.wait()
    raise ServerStartError(f"matchmaking server not listening after {timeout} s:\n"
                           + log.read_text(encoding="utf-8", errors="replace"))


@contextlib.contextmanager
def running_server(services, relay_count, timeout=START_TIMEOUT_S, attempts=ATTEMPTS,
                   reserve=reserve_ports, command=_command, clock=time.monotonic,
                   sleep=time.sleep):
    """Yield a listening `Server`; stop it on exit."""
    with tempfile.TemporaryDirectory(prefix="vw-server-") as directory:
        failures = []
        for attempt in range(attempts):
            lobby_port, first = reserve(relay_count)
            log = Path(directory) / f"server-{attempt}.log"
            process = _start(command(services, lobby_port, first, relay_count), services, log,
                             timeout, clock, sleep)
            if process is not None:
                break
            failures.append(f"attempt {attempt + 1} (lobby {lobby_port}, relay "
                            f"{first}-{first + relay_count - 1}) exited:\n"
                            + log.read_text(encoding="utf-8", errors="replace"))
        else:
            raise ServerStartError("matchmaking server did not start:\n" + "\n".join(failures))
        if failures:
            print(f"matchmaking server started on attempt {attempt + 1}", flush=True)
        server = Server(process, log, lobby_port, first, relay_count)
        try:
            yield server
        finally:
            process.terminate()
            try:
                process.wait(timeout=10)
            except subprocess.TimeoutExpired:
                process.kill()
                process.wait()
