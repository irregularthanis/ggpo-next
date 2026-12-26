#!/usr/bin/env python3
"""Embedder-support contracts (doc/planning/2026-12-14-embedder_support).

Each contract states the behavior the plan delivers. Until its milestone
lands, CTest runs it with ``--expect master-failure``, which passes only when
the specific failure measured on ``master`` is seen; the milestone that fixes
it switches the registration to ``--expect pass``. Any other outcome fails in
both modes, so a broken harness is never mistaken for the known bug.

- delay-increase (M0-T02, fixed by M1): player 1 raises its frame delay from
  0 to 3 at frame 200; both peers must finish with the same checksum.
  master: the sender stops in the udp_proto.cpp ASSERT, or the peers desync.
- max-delay-raise (audit pass 4, L1): with the ceiling at GGPO_MAX_FRAME_DELAY,
  player 1 raises its delay from 0 to 60 at frame 200; both peers must finish
  with the same checksum. master: the 64-frame unacknowledged history fills,
  the sender drops the endpoint, and the peers finish with other checksums.
- close-notice (M0-T04, fixed by M3): player 1 closes its session; player 2
  must report DISCONNECTED_FROM_PEER well before the disconnect timeout.
  master: player 2 only sees it when the timeout expires.
- app-messages (M4, W6): two peers exchange application messages with the
  right sender and content, and the checksum equals a run without them; with
  one side disabled, nothing gets through. Added with the feature (pass only).
- no-input-disconnect (#43, doc/planning/2026-11-26-no_input_disconnect):
  player 1 leaves after the handshake, before its first input; player 2 must
  report the disconnect once, play on alone and match a reference run where
  player 1 was disconnected from frame 0. Three ways to leave: the disconnect
  timeout, a closed session (goodbye), and ggpo_disconnect_player.
  master: player 2 stops in the sync.cpp FindSavedFrameIndex ASSERT.
- synctest-mismatch (M0-T03, fixed by M2): a forced checksum mismatch is
  reported and the session runs on (D2); no synclogs/ files by default (D3).
  master: reported and runs on, but two files per frame in synclogs/.
- synctest-log-callback (1.1.1): with the logs off, each mismatched frame
  still reaches the game's log_game_state, original then replay, and
  SyncTest writes no file of its own.
  1.1.0: log_game_state is never called unless the logs are switched on.
"""

import argparse
import contextlib
import io
import json
import os
import re
import subprocess
import sys
import tempfile
from pathlib import Path

from run_peer_smoke import run_pair

DISCONNECT_TIMEOUT_MS = 5000

# What each run printed and wrote, kept so a contract that ends with an outcome
# other than the expected one shows why (main prints it only then).
EVIDENCE = []


# Run one peer pair, returning (states or None, combined output, error text).
def run_captured(executable, frames, timeout_seconds, env_a, env_b):
    buffer = io.StringIO()
    states, error = None, ""
    with contextlib.redirect_stdout(buffer):
        try:
            result = run_pair(executable, executable, frames, 1,
                              timeout_seconds=timeout_seconds,
                              env_a=env_a, env_b=env_b)
            states = (result["peer_a"], result["peer_b"])
        except (RuntimeError, OSError, ValueError, KeyError) as exception:
            error = f"{type(exception).__name__}: {exception}"
    EVIDENCE.append(
        f"--- peer pair, {frames} frames ---\n{buffer.getvalue()}"
        f"results: {json.dumps(states)}\nerror: {error or 'none'}")
    return states, buffer.getvalue(), error


def delay_increase(executable, timeout_seconds):
    # A peer stopped by an ASSERT leaves the other waiting; keep that bounded.
    common = {"GGPO_SMOKE_DEADLINE_MS": "5000"}
    states, output, error = run_captured(
        executable, 400, timeout_seconds,
        dict(common, GGPO_SMOKE_DELAY_AT="200:3"), common)
    if states:
        return "pass", f"both peers at frame 400, checksum {states[0]['checksum']:08x}"
    if "Assertion: last.frame == -1 || last.frame + 1 ==" in output:
        return "master-failure", "sender stopped in the udp_proto.cpp ASSERT"
    if "peer checksum mismatch" in error:
        return "master-failure", "peers desynchronized"
    return "unexpected", error or "no result"


def max_delay_raise(executable, timeout_seconds):
    common = {"GGPO_SMOKE_DEADLINE_MS": "5000", "GGPO_SMOKE_MAX_DELAY": "60"}
    states, output, error = run_captured(
        executable, 400, timeout_seconds,
        dict(common, GGPO_SMOKE_DELAY_AT="200:60"), common)
    if states:
        return "pass", f"both peers at frame 400, checksum {states[0]['checksum']:08x}"
    if "peer checksum mismatch" in error:
        return "master-failure", "peers desynchronized"
    return "unexpected", error or "no result"


def close_notice(executable, timeout_seconds):
    common = {"GGPO_SMOKE_DISCONNECT_TIMEOUT_MS": str(DISCONNECT_TIMEOUT_MS)}
    states, _, error = run_captured(
        executable, 180, timeout_seconds,
        dict(common, GGPO_SMOKE_CLOSE_ROLE="close"),
        dict(common, GGPO_SMOKE_CLOSE_ROLE="observe"))
    if not states:
        return "unexpected", error or "no result"
    closer, observer = states
    if not observer.get("disconnect_seen"):
        return "unexpected", "the observer never reported the disconnect"
    # Both loopback peers read the same monotonic clock (32-bit milliseconds).
    latency = (observer["disconnect_at_ms"] - closer["closed_at_ms"]) % 2**32
    detail = f"disconnect reported {latency} ms after close"
    # The disconnect came after play, so the harness must not count it as
    # unexpected (older results lack the field).
    if observer.get("unexpected_disconnects", 0) != 0:
        return "unexpected", detail + ", but counted as an unexpected disconnect"
    if latency < DISCONNECT_TIMEOUT_MS // 4:
        return "pass", detail
    if latency >= DISCONNECT_TIMEOUT_MS * 4 // 5:
        return "master-failure", detail + " (the disconnect timeout)"
    return "unexpected", detail


NO_INPUT_FRAMES = 120
NO_INPUT_CASES = (
    # (name, leaving role, staying role, disconnect timeout in ms)
    ("timeout", "leave", "stay", 1000),
    ("goodbye", "quit", "stay", 1000),
    ("disconnect-player", "leave", "drop", 60000),
)


def no_input_case(executable, timeout_seconds, leaving, staying, timeout_ms):
    common = {"GGPO_SMOKE_DISCONNECT_TIMEOUT_MS": str(timeout_ms)}
    buffer = io.StringIO()
    states, error = None, ""
    with contextlib.redirect_stdout(buffer):
        try:
            result = run_pair(
                executable, executable, NO_INPUT_FRAMES, 1,
                timeout_seconds=timeout_seconds,
                env_a=dict(common, GGPO_SMOKE_NO_INPUT_ROLE=leaving),
                env_b=dict(common, GGPO_SMOKE_NO_INPUT_ROLE=staying),
                check_states=False)
            states = (result["peer_a"], result["peer_b"])
        except (RuntimeError, OSError, ValueError, KeyError) as exception:
            error = f"{type(exception).__name__}: {exception}"
    EVIDENCE.append(
        f"--- {leaving}/{staying} ---\n{buffer.getvalue()}"
        f"results: {json.dumps(states)}\nerror: {error or 'none'}")
    if not states:
        if "Assertion: false" in error and "sync.cpp" in error:
            return "master-failure", "player 2 stopped in the sync.cpp ASSERT"
        return "unexpected", error or "no result"
    left, stayed = states
    if left["frame"] != 0:
        return "unexpected", f"the leaving peer played {left['frame']} frames"
    problems = []
    if stayed["frame"] != NO_INPUT_FRAMES:
        problems.append(f"player 2 stopped at frame {stayed['frame']}")
    if stayed["running_events"] != 1:
        problems.append(f"{stayed['running_events']} running events")
    if stayed["unexpected_disconnects"] != 1:
        problems.append(f"{stayed['unexpected_disconnects']} disconnect events")
    if stayed["checksum"] != stayed["reference_checksum"]:
        problems.append(f"checksum {stayed['checksum']:08x}, reference "
                        f"{stayed['reference_checksum']:08x}")
    if problems:
        return "unexpected", ", ".join(problems)
    return "pass", (f"player 2 at frame {NO_INPUT_FRAMES}, one disconnect, "
                    f"checksum equal to the reference")


def no_input_disconnect(executable, timeout_seconds):
    results = []
    for name, leaving, staying, timeout_ms in NO_INPUT_CASES:
        outcome, detail = no_input_case(executable, timeout_seconds,
                                        leaving, staying, timeout_ms)
        results.append((name, outcome, detail))
    detail = "; ".join(f"{name}: {outcome} ({detail})"
                       for name, outcome, detail in results)
    outcomes = {outcome for _, outcome, _ in results}
    if len(outcomes) == 1 and outcomes != {"unexpected"}:
        return outcomes.pop(), detail
    return "unexpected", detail


def app_messages(executable, timeout_seconds):
    # The reference: the same inputs without messages.
    plain, _, error = run_captured(executable, 240, timeout_seconds, {}, {})
    if not plain:
        return "unexpected", f"plain run failed: {error}"
    reference = plain[0]["checksum"]
    both, _, error = run_captured(
        executable, 240, timeout_seconds,
        {"GGPO_SMOKE_APP_MESSAGES": "on"}, {"GGPO_SMOKE_APP_MESSAGES": "on"})
    if not both:
        return "unexpected", f"run with messages failed: {error}"
    a, b = both
    if a["checksum"] != reference or b["checksum"] != reference:
        return "unexpected", "messages changed the game state"
    if a["app_bad"] or b["app_bad"]:
        return "unexpected", f"wrong sender or content: {a}, {b}"
    if a["app_sent"] == 0 or a["app_sent"] != b["app_received"] or \
            b["app_sent"] != a["app_received"]:
        return "unexpected", f"lost messages: {a}, {b}"
    # One side never enables: nothing reaches either side, nothing breaks.
    mixed, _, error = run_captured(
        executable, 240, timeout_seconds,
        {"GGPO_SMOKE_APP_MESSAGES": "on"}, {"GGPO_SMOKE_APP_MESSAGES": "off"})
    if not mixed:
        return "unexpected", f"half-enabled run failed: {error}"
    on, off = mixed
    if on["checksum"] != reference or off["checksum"] != reference:
        return "unexpected", "half-enabled run changed the game state"
    if on["app_sent"] == 0 or off["app_received"] or on["app_received"] or off["app_sent"]:
        return "unexpected", f"a disabled player exchanged messages: {on}, {off}"
    return "pass", (f"{a['app_sent']}+{b['app_sent']} messages delivered with "
                    f"the right sender, checksum unchanged; none through a "
                    f"disabled player")


def synctest_mismatch(executable, timeout_seconds):
    command = [str(executable)]
    launcher = os.environ.get("GGPO_TEST_LAUNCHER")
    if launcher:
        command = [sys.executable, launcher] + command
    # SyncTest writes synclogs/ under the working directory.
    with tempfile.TemporaryDirectory(prefix="ggpo-synctest-mismatch-") as cwd:
        try:
            process = subprocess.run(command, cwd=cwd, capture_output=True,
                                     text=True, timeout=timeout_seconds)
        except subprocess.TimeoutExpired:
            return "unexpected", "timed out"
    output = process.stdout + process.stderr
    EVIDENCE.append(f"--- synctest fixture, exit {process.returncode} ---\n{output}")
    summary = re.search(r"synctest-mismatch: frames=(\d+) synclog_files=(\d+)",
                        output)
    if process.returncode != 0 or not summary:
        return "unexpected", f"exit {process.returncode}: {output[-400:]}"
    frames, files = int(summary.group(1)), int(summary.group(2))
    if "Checksum for frame 30 does not match" not in output:
        return "unexpected", "the mismatch at frame 30 was not reported"
    if frames != 60:
        return "unexpected", f"session stopped at frame {frames}"
    # From M2 the fixture also reports ggpo_get_synctest_result and how often
    # the diagnostic handler saw a mismatch: frames 30-60, first 30.
    result = re.search(r"synctest-result: mismatches=(\d+) first=(-?\d+) "
                       r"handler=(\d+)", output)
    if result and tuple(int(value) for value in result.groups()) != (31, 30, 31):
        return "unexpected", f"wrong SyncTest result: {result.group(0)}"
    detail = f"mismatch reported, 60 frames run, {files} synclog files"
    return ("pass" if files == 0 else "master-failure"), detail


def synctest_log_callback(executable, timeout_seconds):
    command = [str(executable)]
    launcher = os.environ.get("GGPO_TEST_LAUNCHER")
    if launcher:
        command = [sys.executable, launcher] + command
    with tempfile.TemporaryDirectory(prefix="ggpo-synctest-log-callback-") as cwd:
        try:
            process = subprocess.run(command, cwd=cwd, capture_output=True,
                                     text=True, timeout=timeout_seconds)
        except subprocess.TimeoutExpired:
            return "unexpected", "timed out"
    output = process.stdout + process.stderr
    EVIDENCE.append(f"--- synctest log callback, exit {process.returncode} ---\n{output}")
    calls = re.search(r"synctest-log-state: calls=(\d+) first=(\S+) second=(\S+)", output)
    result = re.search(r"synctest-result: mismatches=(\d+)", output)
    files = re.search(r"synctest-mismatch: frames=\d+ synclog_files=(\d+)", output)
    if process.returncode != 0 or not (calls and result and files):
        return "unexpected", f"exit {process.returncode}: {output[-400:]}"
    count, first, second = int(calls.group(1)), calls.group(2), calls.group(3)
    if int(files.group(1)) != 0:
        return "unexpected", f"{files.group(1)} synclog files with the logs off"
    if count == 0:
        return "master-failure", "log_game_state never called with the logs off"
    if count != 2 * int(result.group(1)):
        return "unexpected", f"{count} calls for {result.group(1)} mismatched frames"
    if not (first.endswith("-original.log") and second.endswith("-replay.log")):
        return "unexpected", f"wrong order or names: {first}, {second}"
    return "pass", f"{count} log_game_state calls, original then replay, no files"


CONTRACTS = {
    "delay-increase": delay_increase,
    "max-delay-raise": max_delay_raise,
    "close-notice": close_notice,
    "no-input-disconnect": no_input_disconnect,
    "synctest-mismatch": synctest_mismatch,
    "synctest-log-callback": synctest_log_callback,
    "app-messages": app_messages,
}


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("contract", choices=sorted(CONTRACTS))
    parser.add_argument("executable", type=Path)
    parser.add_argument("--expect", choices=("pass", "master-failure"),
                        required=True)
    parser.add_argument("--timeout", type=int, default=45,
                        help="per-process deadline in seconds")
    args = parser.parse_args()

    observed, detail = CONTRACTS[args.contract](args.executable.resolve(),
                                                args.timeout)
    print(f"embedder-contract {args.contract}: {observed}: {detail} "
          f"(expected {args.expect})")
    if observed != args.expect:
        print("\n".join(EVIDENCE))
    return 0 if observed == args.expect else 1


if __name__ == "__main__":
    sys.exit(main())
