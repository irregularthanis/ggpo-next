#!/usr/bin/env python3
"""Run a program that fails a GGPO assertion and check how the process ends.

    assertion_process.py [--exit N] [--expect RE]... [--reject RE]...
                         [--debugger-wait] -- PROGRAM [ARGS...]

The program's stdout and stderr are checked together, because the Android
device launcher (GGPO_TEST_LAUNCHER) merges them. --exit is the required exit
status. With --debugger-wait the program runs with ggpo.debugger.wait=1 and
must stop itself (SIGSTOP) before it exits; the script then sends SIGCONT.
That case needs a local POSIX child, so it is skipped (exit 77) under a
launcher.
"""

import argparse
import os
import re
import signal
import subprocess
import sys
import tempfile
import time

SKIP = 77
STOP_TIMEOUT_SECONDS = 30
EXIT_TIMEOUT_SECONDS = 60


def wait_for_stop(pid, deadline):
    """Wait until the child stops or exits; returns the waitpid status."""
    while time.monotonic() < deadline:
        waited, status = os.waitpid(pid, os.WNOHANG | os.WUNTRACED)
        if waited == pid:
            return status
        time.sleep(0.05)
    return None


def run_debugger_wait(command, log):
    environment = dict(os.environ, **{"ggpo.debugger.wait": "1"})
    process = subprocess.Popen(command, stdout=log, stderr=subprocess.STDOUT,
                               env=environment)
    status = wait_for_stop(process.pid, time.monotonic() + STOP_TIMEOUT_SECONDS)
    if status is None:
        process.kill()
        os.waitpid(process.pid, 0)
        return None, "the program neither stopped nor exited"
    if not os.WIFSTOPPED(status):
        return None, "the program exited without stopping for a debugger"
    if os.WSTOPSIG(status) != signal.SIGSTOP:
        os.kill(process.pid, signal.SIGKILL)
        os.waitpid(process.pid, 0)
        return None, f"the program stopped on signal {os.WSTOPSIG(status)}, not SIGSTOP"
    os.kill(process.pid, signal.SIGCONT)
    deadline = time.monotonic() + EXIT_TIMEOUT_SECONDS
    while True:
        waited, status = os.waitpid(process.pid, os.WNOHANG)
        if waited == process.pid:
            break
        if time.monotonic() >= deadline:
            os.kill(process.pid, signal.SIGKILL)
            os.waitpid(process.pid, 0)
            return None, "the program did not exit after SIGCONT"
        time.sleep(0.05)
    process.returncode = os.waitstatus_to_exitcode(status) \
        if hasattr(os, "waitstatus_to_exitcode") else \
        (os.WEXITSTATUS(status) if os.WIFEXITED(status) else -os.WTERMSIG(status))
    return process.returncode, None


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--exit", type=int, default=1, dest="exit_code")
    parser.add_argument("--expect", action="append", default=[])
    parser.add_argument("--reject", action="append", default=[])
    parser.add_argument("--debugger-wait", action="store_true")
    parser.add_argument("command", nargs=argparse.REMAINDER)
    args = parser.parse_args(argv)
    command = args.command[1:] if args.command[:1] == ["--"] else args.command
    if not command:
        parser.error("no program given")

    launcher = os.environ.get("GGPO_TEST_LAUNCHER")
    if args.debugger_wait:
        if launcher or os.name != "posix":
            print("skipped: the debugger wait needs a local POSIX process")
            return SKIP
    elif launcher:
        command = [sys.executable, launcher] + command

    with tempfile.TemporaryFile(mode="w+") as log:
        if args.debugger_wait:
            code, error = run_debugger_wait(command, log)
        else:
            error = None
            try:
                code = subprocess.run(command, stdout=log, stderr=subprocess.STDOUT,
                                      timeout=EXIT_TIMEOUT_SECONDS).returncode
            except subprocess.TimeoutExpired:
                code, error = None, "the program did not exit"
        log.seek(0)
        output = log.read()

    problems = [error] if error else []
    if error is None and code != args.exit_code:
        problems.append(f"exit status {code}, expected {args.exit_code}")
    problems += [f"missing output matching {pattern!r}"
                 for pattern in args.expect if not re.search(pattern, output)]
    problems += [f"unexpected output matching {pattern!r}"
                 for pattern in args.reject if re.search(pattern, output)]
    print(output, end="" if output.endswith("\n") or not output else "\n")
    if problems:
        for problem in problems:
            print(f"assertion process: {problem}")
        return 1
    print("assertion process: pass")
    return 0


if __name__ == "__main__":
    sys.exit(main())
