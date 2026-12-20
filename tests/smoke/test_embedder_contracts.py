#!/usr/bin/env python3
"""The embedder-contract harness shows its evidence when an outcome is off.

The peers are replaced by stubs, so these run without a build. The first case
is the macOS run of 2026-12-19 (job 155947594778): the observer never
reported the disconnect, and the log said nothing more.
"""

import contextlib
import io
import subprocess
import sys
import unittest
from unittest import mock

import embedder_contracts as contracts


def peers(observer_seen, latency_ms=5100, output="peer-smoke: player=1 frame=180\n"):
    def run_pair(executable_a, executable_b, frames, run_number, **_):
        print(output, end="")
        closer = {"frame": frames, "closed_at_ms": 1000}
        observer = {"frame": frames, "disconnect_seen": observer_seen,
                    "disconnect_at_ms": 1000 + latency_ms, "unexpected_disconnects": 0}
        return {"peer_a": closer, "peer_b": observer}
    return run_pair


class Evidence(unittest.TestCase):
    def setUp(self):
        contracts.EVIDENCE.clear()

    def main(self, *argv):
        out = io.StringIO()
        with mock.patch.object(sys, "argv", ["embedder_contracts.py", *argv]), \
                contextlib.redirect_stdout(out):
            code = contracts.main()
        return code, out.getvalue()

    def test_a_missing_disconnect_prints_both_peers_and_results(self):
        with mock.patch.object(contracts, "run_pair", peers(False)):
            code, out = self.main("close-notice", "peer", "--expect", "master-failure")
        self.assertEqual(code, 1)
        self.assertIn("unexpected: the observer never reported the disconnect", out)
        self.assertIn("--- peer pair, 180 frames ---", out)
        self.assertIn("peer-smoke: player=1 frame=180", out)
        self.assertIn('"disconnect_seen": false', out)
        self.assertIn('"closed_at_ms": 1000', out)

    def test_the_expected_outcome_prints_no_evidence(self):
        with mock.patch.object(contracts, "run_pair", peers(True)):
            code, out = self.main("close-notice", "peer", "--expect", "master-failure")
        self.assertEqual(code, 0)
        self.assertIn("master-failure: disconnect reported 5100 ms after close", out)
        self.assertNotIn("--- peer pair", out)

    def test_a_pass_where_the_bug_was_expected_shows_evidence_too(self):
        with mock.patch.object(contracts, "run_pair", peers(True, latency_ms=40)):
            code, out = self.main("close-notice", "peer", "--expect", "master-failure")
        self.assertEqual(code, 1)
        self.assertIn("--- peer pair, 180 frames ---", out)

    def test_a_failed_pair_shows_the_error(self):
        def failing(*_, **__):
            print("peer-smoke: player=2 timed out waiting for GGPO running event")
            raise RuntimeError("peer 2 exited with 1")
        with mock.patch.object(contracts, "run_pair", failing):
            code, out = self.main("close-notice", "peer", "--expect", "master-failure")
        self.assertEqual(code, 1)
        self.assertIn("timed out waiting for GGPO running event", out)
        self.assertIn("error: RuntimeError: peer 2 exited with 1", out)
        self.assertIn("results: null", out)

    def test_an_unexpected_synctest_run_shows_its_output(self):
        finished = subprocess.CompletedProcess([], 0, stdout="no summary here\n", stderr="")
        with mock.patch.object(contracts.subprocess, "run", return_value=finished):
            code, out = self.main("synctest-mismatch", "fixture", "--expect", "master-failure")
        self.assertEqual(code, 1)
        self.assertIn("--- synctest fixture, exit 0 ---", out)
        self.assertIn("no summary here", out)


if __name__ == "__main__":
    unittest.main()
