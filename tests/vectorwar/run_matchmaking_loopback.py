#!/usr/bin/env python3
"""Real Vector War sessions through matchmaking, hole punching and the relay.

Starts the matchmaking server on loopback and one VectorWarHeadless per player
in --matchmaking mode. Every player must reach the target frame with the same
deterministic state; two players must reach Vector War's frozen checksum, the
same one direct play and the E2E matrix use. With hole punching every pair
must end on the direct path; with --relay-only every pair stays on the relay.

Every player runs under the completion barrier (GGPO_SMOKE_READY_FILE and
GGPO_SMOKE_FINALIZE_FILE): a player's ready file exists while its own paths are
settled, and none exits until all are ready at once, so a player whose direct
paths fell back under load still has peers to recover with. The stall round
makes that happen on purpose (POSIX only): once all are ready, one player is
frozen for 1.5 s with SIGSTOP, the path thread included, as an overloaded
machine can; every pair must still end direct.
"""

import argparse
import json
import os
import signal
import re
import socket
import subprocess
import sys
import tempfile
import time
from pathlib import Path

FROZEN_TWO_PLAYER_CHECKSUM = 0xB3381958
PATH_LINE = re.compile(r"vectorwar-path: player=(\d+) peer=(\d+) route=(\w+)")


def free_ports(count):
    sockets = []
    try:
        for _ in range(count):
            s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
            s.bind(("127.0.0.1", 0))
            sockets.append(s)
        return [s.getsockname()[1] for s in sockets]
    finally:
        for s in sockets:
            s.close()


BARRIER_DEADLINE_S = 30
STALL_S = 1.5
CAN_STALL = hasattr(signal, "SIGSTOP")


def wait_all_ready(processes, ready_files, end):
    """True once every running player's ready file exists at the same time."""
    while time.monotonic() < end:
        if any(process.poll() is not None for process in processes):
            return False  # a player failed; let its error surface
        if all(ready.exists() for ready in ready_files):
            return True
        time.sleep(0.05)
    return False


def release_when_ready(processes, ready_files, finalize, stall=None,
                       deadline_s=BARRIER_DEADLINE_S):
    """Finalize once all players are ready; with stall, freeze that player first.

    The frozen player's and its peers' paths fall back; after a grace second
    for that to show, the harness waits for every player to be settled again.
    """
    end = time.monotonic() + deadline_s
    ready = wait_all_ready(processes, ready_files, end)
    if ready and stall is not None:
        processes[stall].send_signal(signal.SIGSTOP)
        time.sleep(STALL_S)
        processes[stall].send_signal(signal.SIGCONT)
        time.sleep(1.0)
        ready = wait_all_ready(processes, ready_files, end)
    finalize.write_text("finalize\n", encoding="utf-8")
    return ready


def session(headless, services, players, relay_only, frames=180, stall=None):
    """Play one matchmade session; stall is the index of a player to freeze."""
    lobby_port, *relay = free_ports(1 + players)
    first = min(relay)
    server = subprocess.Popen(
        [sys.executable, "-m", "matchmaking", "--host", "127.0.0.1", "--port", str(lobby_port),
         "--relay-ports", f"{first}-{first + players - 1}"],
        cwd=services, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True)
    time.sleep(0.5)
    try:
        with tempfile.TemporaryDirectory(prefix="vw-mm-") as directory:
            root = Path(directory)
            results = [root / f"player{i}.json" for i in range(players)]
            ready_files = [root / f"player{i}.ready" for i in range(players)]
            finalize = root / "finalize"
            command = lambda result: ([str(headless), "--matchmaking", f"127.0.0.1:{lobby_port}",
                                       str(players), "-", str(frames), str(result)]
                                      + (["--relay-only"] if relay_only else []))

            def environment(index):
                return dict(os.environ, GGPO_SMOKE_READY_FILE=str(ready_files[index]),
                            GGPO_SMOKE_FINALIZE_FILE=str(finalize))

            # Output goes to files: the barrier keeps players running while
            # the harness polls, and a full pipe would block them.
            logs = [root / f"player{i}.log" for i in range(players)]
            handles = [log.open("w", encoding="utf-8") for log in logs]
            processes = [subprocess.Popen(command(result), stdout=handle,
                                          stderr=subprocess.STDOUT, text=True,
                                          env=environment(index))
                         for index, (result, handle) in enumerate(zip(results, handles))]
            try:
                release_when_ready(processes, ready_files, finalize, stall)
                for process in processes:
                    process.wait(timeout=120)
            finally:
                for process in processes:
                    if process.poll() is None:
                        process.kill()
                for handle in handles:
                    handle.close()
            outputs = [log.read_text(encoding="utf-8") for log in logs]
            for process, output in zip(processes, outputs):
                print(output, end="")
                if process.returncode != 0:
                    raise SystemExit(f"{players} players: a session failed ({process.returncode})")
            reports = [json.loads(r.read_text(encoding="utf-8")) for r in results]
            routes = [m.groups() for output in outputs for m in PATH_LINE.finditer(output)]
            return reports, routes
    finally:
        server.terminate()
        server.wait(timeout=10)


def check(name, reports, routes, players, expect_route):
    frames = {r["frame"] for r in reports}
    checksums = {r["checksum"] for r in reports}
    if frames != {180}:
        raise SystemExit(f"{name}: frames {frames}")
    if len(checksums) != 1:
        raise SystemExit(f"{name}: peers diverged: {checksums}")
    checksum = checksums.pop()
    if players == 2 and checksum != FROZEN_TWO_PLAYER_CHECKSUM:
        raise SystemExit(f"{name}: checksum {checksum:08x}, expected frozen {FROZEN_TWO_PLAYER_CHECKSUM:08x}")
    if len(routes) != players * (players - 1):
        raise SystemExit(f"{name}: expected {players * (players - 1)} route lines, got {routes}")
    wrong = [r for r in routes if r[2] != expect_route]
    if wrong:
        raise SystemExit(f"{name}: expected every pair on {expect_route}, got {wrong}")
    print(f"PASS {name}: {players} players, checksum {checksum:08x}, every pair {expect_route}")


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("headless", type=Path)
    parser.add_argument("services", type=Path, help="services/matchmaking")
    args = parser.parse_args()
    for players in (2, 3, 4):
        check("hole punching", *session(args.headless, args.services, players, False), players, "direct")
    if CAN_STALL:
        check("stall recovery", *session(args.headless, args.services, 3, False, stall=2),
              3, "direct")
    else:
        print("SKIP stall recovery: needs SIGSTOP (POSIX)")
    check("relay fallback", *session(args.headless, args.services, 2, True), 2, "relay")


if __name__ == "__main__":
    main()
