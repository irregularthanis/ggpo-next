#!/usr/bin/env python3
"""Coordinate role 2 locally against a published role-1 native peer agent."""

import argparse
import json
import os
import time
from pathlib import Path

from control import derive_key
from control_client import ControlClient
from peer_agent import PeerSupervisor, describe_exit
from rendezvous import DeploymentRendezvous, GitHubTransport
from result_schema import expected_state, validate_pair


def required_environment():
    names = ("GITHUB_REPOSITORY", "GITHUB_SHA", "GITHUB_RUN_ID",
             "GITHUB_RUN_ATTEMPT", "GITHUB_TOKEN", "GGPO_E2E_SESSION_SECRET")
    missing = [name for name in names if not os.environ.get(name)]
    if missing:
        raise SystemExit(f"missing environment: {', '.join(missing)}")


# The agent waits up to COLLECT_WAIT for player 1 to exit before answering
# collect, so the control socket must wait longer than that. Until 1.1.0 both
# were 20 s, and a slow exit surfaced as a socket timeout.
COLLECT_WAIT = 20
CONTROL_TIMEOUT = COLLECT_WAIT + 15


def release_failed_remote(remote, prepared):
    """Stop role 1 after a failed session. A role 1 that never prepared still
    gets shutdown; until 1.1.0 a failed prepare left it serving until its own
    timeout."""
    requests = ([("cancel", None)] if prepared else []) + [("shutdown", {"passed": False})]
    for operation, arguments in requests:
        try:
            if arguments is None:
                remote.request(operation)
            else:
                remote.request(operation, arguments)
        except (OSError, RuntimeError, ValueError):
            pass


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--workspace", type=Path, required=True)
    parser.add_argument("--executable", required=True)
    parser.add_argument("--player1-executable", required=True)
    parser.add_argument("--local-address", required=True)
    # Large matrices queue role jobs independently across OS runner pools.
    parser.add_argument("--rendezvous-timeout", type=int, default=600)
    parser.add_argument("--session-id", required=True)
    parser.add_argument("--scenario", required=True)
    parser.add_argument("--player1-platform", required=True)
    parser.add_argument("--player2-platform", required=True)
    parser.add_argument("--frames", type=int, default=180)
    parser.add_argument("--fixture", choices=("smoke", "vectorwar"),
                        default="smoke")
    parser.add_argument("--player1-port", type=int, default=24872)
    parser.add_argument("--player2-port", type=int, default=24873)
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()
    required_environment()

    key = derive_key(os.environ["GGPO_E2E_SESSION_SECRET"],
                     os.environ["GITHUB_REPOSITORY"], os.environ["GITHUB_SHA"],
                     os.environ["GITHUB_RUN_ID"], os.environ["GITHUB_RUN_ATTEMPT"])
    rendezvous = DeploymentRendezvous(
        GitHubTransport(os.environ["GITHUB_REPOSITORY"], os.environ["GITHUB_TOKEN"],
                        os.environ.get("GITHUB_API_URL", "https://api.github.com")),
        os.environ["GITHUB_REPOSITORY"], os.environ["GITHUB_SHA"],
        os.environ["GITHUB_RUN_ID"], os.environ["GITHUB_RUN_ATTEMPT"],
        args.session_id,
    )
    _, endpoint = rendezvous.discover(deadline_seconds=args.rendezvous_timeout)
    workspace = args.workspace.resolve()
    local = PeerSupervisor(workspace)
    local.prepare({"executable": args.executable, "result": "evidence/player2.json",
                   "ready": "evidence/player2.ready",
                   "finalize": "evidence/player2.finalize"})
    run_id = f"{os.environ['GITHUB_RUN_ID']}-{os.environ['GITHUB_RUN_ATTEMPT']}"
    common = {"scenario": args.scenario, "run_id": run_id,
              "session_id": args.session_id, "frames": args.frames}
    expected_checksum = expected_state(args.frames, args.fixture)["canonical_checksum"]
    remote_prepared = False
    shutdown_sent = False
    try:
        with ControlClient(endpoint["address"], endpoint["control_port"], key,
                           args.session_id, timeout=CONTROL_TIMEOUT) as remote:
            try:
                remote.request("prepare", {
                    "executable": args.player1_executable,
                    "result": "evidence/player1.json",
                    "ready": "evidence/player1.ready",
                    "finalize": "evidence/player1.finalize",
                })
                remote_prepared = True
                remote.request("launch-peer", {
                    **common, "player": 1, "platform": args.player1_platform,
                    "local_port": args.player1_port, "remote_port": args.player2_port,
                    "remote_ip": args.local_address, "log": "evidence/player1.log",
                })
                local.launch_peer({
                    **common, "player": 2, "platform": args.player2_platform,
                    "local_port": args.player2_port, "remote_port": args.player1_port,
                    "remote_ip": endpoint["address"], "log": "evidence/player2.log",
                })
                deadline = time.monotonic() + 60
                while time.monotonic() < deadline:
                    remote_status = remote.request("status")
                    local_status = local.status({})
                    statuses = (remote_status, local_status)
                    if all(
                        status["ready"] and status["frame"] == args.frames and
                        status["canonical_checksum"] == expected_checksum
                        for status in statuses
                    ):
                        break
                    if remote_status["returncode"] not in (None, 0) or \
                            local_status["returncode"] not in (None, 0):
                        raise RuntimeError(
                            "peer exited before the completion barrier: "
                            f"player 1 {describe_exit(remote_status['returncode'])}, "
                            f"frame {remote_status['frame']}; "
                            f"player 2 {describe_exit(local_status['returncode'])}, "
                            f"frame {local_status['frame']}")
                    time.sleep(0.1)
                else:
                    raise TimeoutError("both peers did not reach the completion barrier")

                # Release both peers before collecting either result so one
                # side cannot keep correcting state after the other exits.
                local.finalize({})
                remote.request("finalize")
                player1 = remote.request("collect", {"timeout": COLLECT_WAIT})
                local.process.wait(timeout=COLLECT_WAIT)
                player2 = local.collect({})
                report = validate_pair(
                    player1, player2, args.frames, scenario=args.scenario,
                    run_id=run_id, session_id=args.session_id,
                    platforms=(args.player1_platform, args.player2_platform),
                    fixture=args.fixture,
                )
                args.out.parent.mkdir(parents=True, exist_ok=True)
                args.out.write_text(json.dumps(report, indent=2, sort_keys=True) + "\n",
                                    encoding="utf-8")
                remote.request("shutdown", {"passed": True})
                shutdown_sent = True
                print(json.dumps(report, indent=2, sort_keys=True))
            finally:
                if not shutdown_sent:
                    release_failed_remote(remote, remote_prepared)
    finally:
        local.cancel({})


if __name__ == "__main__":
    main()
