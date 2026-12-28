#!/usr/bin/env python3
"""Prove the Vector War application runner rejects controlled failures."""

import argparse
import os
import subprocess
import sys
import tempfile
from pathlib import Path

from run_headless_loopback import run_pair, run_vectorwar_pair


def expect_failure(name, executable, expected, timeout_seconds=15):
    try:
        run_vectorwar_pair(executable, name, name, timeout_seconds)
    except RuntimeError as error:
        if expected not in str(error):
            raise RuntimeError(
                f"{name} produced the wrong diagnostic: {error}"
            )
        print(f"vectorwar-negative: {name}: pass ({error})")
        return
    raise RuntimeError(f"{name} was not detected")


def expect_rejected_arguments(executable):
    """Ports above 65535 are refused (before 1.1.0 they wrapped around)."""
    with tempfile.TemporaryDirectory(prefix="vw-negative-") as directory:
        result = str(Path(directory) / "result.json")
        # Through the same launcher as the pairs (Android: adb on the device).
        launcher = os.environ.get("GGPO_TEST_LAUNCHER")
        prefix = [sys.executable, launcher] if launcher else []
        for args in (["1", "70000", "7001", "10", result], ["1", "7000", "70001", "10", result]):
            run = subprocess.run([*prefix, str(executable), *args], stdout=subprocess.PIPE,
                                 stderr=subprocess.STDOUT, text=True, timeout=10)
            if run.returncode != 2 or "invalid Vector War headless arguments" not in run.stdout:
                raise RuntimeError(f"{args} was not rejected: {run.returncode} {run.stdout!r}")
    print("vectorwar-negative: ports above 65535: pass")


def expect_ready_write_reported(executable):
    """A ready file that cannot be written fails the run with a message."""
    if os.environ.get("GGPO_TEST_LAUNCHER"):
        # The launcher maps every *_FILE path to a writable file on the
        # device, so an unwritable path cannot be expressed there.
        print("vectorwar-negative: ready file: skipped under GGPO_TEST_LAUNCHER")
        return
    with tempfile.TemporaryDirectory(prefix="vw-negative-") as directory:
        env = {"GGPO_SMOKE_READY_FILE": str(Path(directory) / "missing" / "ready.json"),
               "GGPO_SMOKE_FINALIZE_FILE": str(Path(directory) / "finalize")}
        try:
            run_pair(executable, executable, 180, 1, env_a=env, timeout_seconds=30)
        except RuntimeError as error:
            if "cannot write the ready file" not in str(error):
                raise RuntimeError(f"ready-file failure without its message: {error}")
            print("vectorwar-negative: ready file: pass")
            return
    raise RuntimeError("an unwritable ready file was not detected")


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("executable", type=Path)
    args = parser.parse_args()
    executable = args.executable.resolve()

    expect_failure("startup", executable, "fault: startup", 2)
    expect_failure("timeout", executable, "peer smoke timed out", 2)
    expect_failure("mismatch", executable, "peer checksum mismatch")
    expect_failure("shutdown", executable, "fault: shutdown")
    expect_failure("no_rollback", executable, "completed without rollback")
    expect_rejected_arguments(executable)
    expect_ready_write_reported(executable)


if __name__ == "__main__":
    main()
