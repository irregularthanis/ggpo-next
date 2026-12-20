"""The manual macOS network diagnostics workflow and its repeat script.

The script runs with a stub `ctest` (fails on chosen iterations and leaves a
GGPO log behind, as ggpo.log=1 does) and a stub `lsof`, so it runs on any
POSIX machine without a build.
"""

import os
import pathlib
import re
import stat
import subprocess
import sys
import tempfile
import unittest

ROOT = pathlib.Path(__file__).resolve().parents[3]
SCRIPT = ROOT / ".github" / "ci" / "macos_network_repeat.sh"
WORKFLOW = ROOT / ".github" / "workflows" / "macos-network-diagnostics.yml"

# bash, not sh: dash (Ubuntu's /bin/sh) drops variables with a dot in their
# name, such as ggpo.log, from the environment it passes on. The real ctest is
# a binary and passes them through.
CTEST = """#!/usr/bin/env bash
# Stub: record the GGPO log setting and arguments, fail on FAIL_ON iterations.
count=$(cat "$STATE/count" 2>/dev/null || echo 0); count=$((count + 1))
echo "$count" > "$STATE/count"
echo "ggpo.log=$(printenv ggpo.log) args=$*" >> "$STATE/calls"
mkdir -p "$BUILD_DIR/tests" "$BUILD_DIR/Testing/Temporary"
echo "Udp bound to port: 50000." > "$BUILD_DIR/tests/log-$count.log"
echo "last test $count" > "$BUILD_DIR/Testing/Temporary/LastTest.log"
for n in $FAIL_ON; do
  if [ "$n" = "$count" ]; then
    echo "13/39 Test #13: macos_peer_loopback ......................***Failed   15.12 sec"
    exit 8
  fi
done
echo "100% tests passed"
"""


def executable(path, text):
    path.write_text(text)
    path.chmod(path.stat().st_mode | stat.S_IXUSR)


@unittest.skipIf(sys.platform.startswith("win"), "POSIX shell script")
class RepeatScript(unittest.TestCase):
    def run_script(self, iterations, fail_on):
        work = pathlib.Path(tempfile.mkdtemp())
        stubs, state = work / "bin", work / "state"
        stubs.mkdir()
        state.mkdir()
        executable(stubs / "ctest", CTEST)
        executable(stubs / "lsof", "#!/bin/sh\necho 'COMMAND PID USER FD TYPE NAME'\n")
        summary = work / "summary.md"
        env = dict(os.environ, PATH=f"{stubs}:{os.environ['PATH']}", STATE=str(state),
                   BUILD_DIR=str(work / "build"), ITERATIONS=str(iterations),
                   PARALLEL="3", RUNNER="macos-26", FAIL_ON=fail_on,
                   GITHUB_STEP_SUMMARY=str(summary))
        result = subprocess.run(["bash", str(SCRIPT)], cwd=work, env=env,
                                capture_output=True, text=True, timeout=60)
        return result, work / "diag", state, summary.read_text()

    def test_failing_iterations_keep_their_evidence(self):
        result, diag, state, summary = self.run_script(4, "2 4")
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(sorted(p.name for p in diag.glob("fail-*")), ["fail-2", "fail-4"])
        # Only that iteration's GGPO log, not earlier ones.
        self.assertEqual([p.name for p in (diag / "fail-2").glob("log-*.log")], ["log-2.log"])
        self.assertIn("last test 4", (diag / "fail-4" / "LastTest.log").read_text())
        self.assertEqual(len((diag / "failures.txt").read_text().splitlines()), 2)
        self.assertIn("2 of 4 iterations had a failing test.", summary)
        self.assertIn("| `macos_peer_loopback` | 2 |", summary)

    def test_every_run_has_ggpo_logging_and_the_requested_parallelism(self):
        _, diag, state, _ = self.run_script(2, "")
        calls = (state / "calls").read_text().splitlines()
        self.assertEqual(len(calls), 2)
        for call in calls:
            self.assertIn("ggpo.log=1", call)
            self.assertIn("-L network|embedder", call)
            self.assertIn("--parallel 3", call)
        self.assertEqual(sorted(p.name for p in diag.glob("ctest-*.txt")),
                         ["ctest-1.txt", "ctest-2.txt"])

    def test_a_clean_run_reports_no_failures(self):
        result, diag, _, summary = self.run_script(3, "")
        self.assertEqual(result.returncode, 0)
        self.assertEqual(list(diag.glob("fail-*")), [])
        self.assertIn("0 of 3 iterations had a failing test.", summary)
        self.assertNotIn("| Test |", summary)

    def test_udp_sockets_are_sampled(self):
        _, diag, _, _ = self.run_script(1, "")
        self.assertIn("COMMAND PID USER FD TYPE NAME", (diag / "udp-sockets.txt").read_text())


class Workflow(unittest.TestCase):
    def setUp(self):
        self.text = WORKFLOW.read_text(encoding="utf-8")

    def test_runs_only_by_hand(self):
        triggers = self.text[self.text.index("\non:"):self.text.index("\nconcurrency:")]
        self.assertIn("workflow_dispatch:", triggers)
        for automatic in ("pull_request", "push:", "schedule:"):
            self.assertNotIn(automatic, triggers)

    def test_every_macos_runner_one_and_three_at_a_time(self):
        self.assertIn("runner: [macos-15, macos-26, macos-15-intel, macos-26-intel]", self.text)
        self.assertIn("parallel: [1, 3]", self.text)
        cap = int(re.search(r"max-parallel:\s*(\d+)", self.text).group(1))
        self.assertLessEqual(cap, 4)

    def test_runs_the_script_and_always_uploads(self):
        self.assertIn("run: .github/ci/macos_network_repeat.sh", self.text)
        upload = self.text[self.text.index("name: Upload the evidence"):]
        self.assertIn("if: always()", upload)
        self.assertIn("path: diag", upload)


if __name__ == "__main__":
    unittest.main()
