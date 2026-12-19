"""Which macOS failures runner_availability.py excuses.

The job shapes mirror real runs: a job that never got a runner (run 50094090468,
job 154447931610: cancelled, runner_id 0, no steps, "not acquired"
annotation), its Linux partner failing after the wait (154449089874), and a
pair where both roles ran and failed on a rendezvous API error (154449090364).
"""

import io
import json
import pathlib
import sys
import unittest
import urllib.error
from unittest import mock

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1]))
import runner_availability as r  # noqa: E402

NOT_ACQUIRED = ["The job was not acquired by Runner of type hosted even after multiple attempts",
                "Due to capacity constraints, jobs targeting macOS arm64 runners may "
                "experience longer queue times."]


def job(name, conclusion, label="macos-15", runner=True, annotations=()):
    return {"name": name, "conclusion": conclusion, "labels": [label],
            "runner_id": 1000018985 if runner else 0,
            "steps": [{"name": "Set up job"}] if runner else [],
            "annotations": list(annotations)}


def unacquired(name, label="macos-15"):
    return job(name, "cancelled", label, runner=False, annotations=NOT_ACQUIRED)


class MacOSCompatibility(unittest.TestCase):
    def test_build_without_runner_and_skipped_tests_pass(self):
        ok, excused, genuine, _ = r.assess([
            unacquired("macOS universal build"),
            job("macOS tests (macos-15)", "skipped"),
            job("macOS tests (macos-26)", "skipped"),
        ], "macos")
        self.assertTrue(ok)
        self.assertEqual(genuine, [])
        self.assertEqual(len(excused), 3)

    def test_one_test_runner_missing_passes(self):
        ok, excused, _, _ = r.assess([
            job("macOS universal build", "success"),
            job("macOS tests (macos-15)", "success"),
            unacquired("macOS tests (macos-26-intel)", "macos-26-intel"),
        ], "macos")
        self.assertTrue(ok)
        self.assertEqual(excused, ["macOS tests (macos-26-intel)"])

    def test_a_test_that_ran_and_failed_still_fails(self):
        ok, _, genuine, _ = r.assess([
            job("macOS universal build", "success"),
            job("macOS tests (macos-15)", "failure"),
            unacquired("macOS tests (macos-26)", "macos-26"),
        ], "macos")
        self.assertFalse(ok)
        self.assertEqual(genuine, ["macOS tests (macos-15): failure"])

    def test_a_cancelled_queued_job_without_the_annotation_fails(self):
        # Cancelled by a person before it started: no runner, no steps, but
        # no "not acquired" annotation.
        ok, _, genuine, _ = r.assess([
            job("macOS universal build", "cancelled", runner=False),
        ], "macos")
        self.assertFalse(ok)
        self.assertEqual(genuine, ["macOS universal build: cancelled"])

    def test_non_macos_runner_shortage_is_not_excused(self):
        ok, _, genuine, _ = r.assess([
            unacquired("changes / classify", "ubuntu-24.04"),
        ], "macos")
        self.assertFalse(ok)
        self.assertEqual(len(genuine), 1)


class NativeE2E(unittest.TestCase):
    def test_partner_of_a_role_without_runner_is_excused(self):
        ok, excused, genuine, pairs = r.assess([
            job("Build native macOS peer", "success"),
            job("macos / smoke / linux-macos / role 1", "failure", "ubuntu-24.04"),
            unacquired("macos / smoke / linux-macos / role 2"),
            job("macos / smoke / macos-linux / role 1", "success"),
            job("macos / smoke / macos-linux / role 2", "success", "ubuntu-24.04"),
            job("smoke / linux-linux / role 1", "failure", "ubuntu-24.04"),
        ], "e2e")
        self.assertTrue(ok, genuine)
        self.assertEqual(pairs, [("smoke", "linux-macos")])
        self.assertEqual(len(excused), 2)

    def test_pair_that_ran_and_failed_still_fails(self):
        # Both roles had runners and failed on a rendezvous API error.
        ok, _, genuine, _ = r.assess([
            job("Build native macOS peer", "success"),
            job("macos / smoke / macos-linux / role 1", "failure"),
            job("macos / smoke / macos-linux / role 2", "failure", "ubuntu-24.04"),
        ], "e2e")
        self.assertFalse(ok)
        self.assertEqual(len(genuine), 2)

    def test_build_without_runner_excuses_every_skipped_pair(self):
        ok, _, _, pairs = r.assess([
            unacquired("Build native macOS peer"),
            job("macos / smoke / macos-linux / role 1", "skipped"),
            job("macos / smoke / macos-linux / role 2", "skipped", "ubuntu-24.04"),
            job("macos / vectorwar / vectorwar-macos-macos / role 1", "skipped"),
        ], "e2e")
        self.assertTrue(ok)
        self.assertEqual(pairs, [("smoke", "macos-linux"),
                                 ("vectorwar", "vectorwar-macos-macos")])

    def test_unrelated_pair_failure_is_not_excused(self):
        ok, _, genuine, _ = r.assess([
            job("Build native macOS peer", "success"),
            unacquired("macos / smoke / linux-macos / role 2"),
            job("macos / smoke / linux-macos / role 1", "failure", "ubuntu-24.04"),
            job("macos / smoke / windows-macos / role 1", "failure", "windows-2022"),
            job("macos / smoke / windows-macos / role 2", "success"),
        ], "e2e")
        self.assertFalse(ok)
        self.assertEqual(genuine, ["macos / smoke / windows-macos / role 1: failure"])


class FakeTransport:
    """Answers the two job-list pages and the annotation lookups."""

    def __init__(self, pages, annotations):
        self.pages = pages
        self.annotations = annotations
        self.paths = []

    def request(self, method, path, payload=None, deadline=None):
        self.paths.append((method, path))
        if "/jobs?" in path:
            page = int(path.rsplit("page=", 1)[1])
            return {"jobs": self.pages[page - 1]}
        job_id = int(path.split("/")[2])
        return [{"message": note} for note in self.annotations[job_id]]


class FetchJobs(unittest.TestCase):
    """The API reader pages through jobs and reads annotations only where needed."""

    def test_pages_and_annotations(self):
        full = [{"id": n, "conclusion": "success", "runner_id": 7} for n in range(100)]
        last = [{"id": 500, "conclusion": "cancelled", "runner_id": 0},
                {"id": 501, "conclusion": "failure", "runner_id": 9}]
        transport = FakeTransport([full, last], {500: NOT_ACQUIRED})
        jobs = r.fetch_jobs(transport, "42")
        self.assertEqual(len(jobs), 102)
        self.assertEqual(jobs[100]["annotations"], NOT_ACQUIRED)
        self.assertEqual(jobs[101]["annotations"], [])
        self.assertEqual(transport.paths, [
            ("GET", "/actions/runs/42/jobs?filter=latest&per_page=100&page=1"),
            ("GET", "/actions/runs/42/jobs?filter=latest&per_page=100&page=2"),
            ("GET", "/check-runs/500/annotations"),
        ])

    def test_a_rate_limited_lookup_waits_for_the_reset(self):
        replies = iter([
            urllib.error.HTTPError(
                "u", 403, "rate limited",
                {"X-RateLimit-Remaining": "0", "X-RateLimit-Reset": "1030"},
                io.BytesIO(b'{"message": "API rate limit exceeded for installation."}')),
            json.dumps({"jobs": []}).encode(),
        ])

        def urlopen(request, timeout):
            reply = next(replies)
            if isinstance(reply, Exception):
                raise reply
            response = mock.MagicMock()
            response.__enter__.return_value.read.return_value = reply
            return response
        sleeps = []
        transport = r.GitHubTransport("owner/repo", "token", sleep=sleeps.append,
                                      now=lambda: 1000)
        with mock.patch("urllib.request.urlopen", urlopen):
            self.assertEqual(r.fetch_jobs(transport, "42"), [])
        self.assertEqual(sleeps, [31])


class Workflows(unittest.TestCase):
    """Both macOS aggregate checks consult the script, with the token scopes
    it needs (actions: read for jobs, checks: read for annotations)."""

    def read(self, name):
        root = pathlib.Path(__file__).resolve().parents[2]
        return (root / "workflows" / name).read_text(encoding="utf-8")

    def test_macos_compatibility_aggregate(self):
        text = self.read("macos-compatibility.yml")
        final = text[text.index("name: Complete macOS compatibility"):]
        self.assertIn("runner_availability.py --scope macos", final)
        self.assertIn("actions: read", final)
        self.assertIn("checks: read", final)

    def test_macos_aggregate_checks_out_the_transport(self):
        text = self.read("macos-compatibility.yml")
        final = text[text.index("name: Complete macOS compatibility"):]
        checkout = final[final.index("sparse-checkout"):final.index("- name:", final.index("sparse-checkout"))]
        self.assertIn(".github/ci", checkout)
        self.assertIn("tests/e2e", checkout)

    def test_native_e2e_aggregate(self):
        text = self.read("cross-platform-e2e.yml")
        final = text[text.index("name: Complete native E2E matrix"):]
        self.assertIn("runner_availability.py --scope e2e", final)
        self.assertIn("--excused excused-macos-pairs.txt", final)
        self.assertIn("checks: read", final)
        self.assertIn("deployments: write", final)
        # Non-macOS builds and pairs are still required as before.
        for needed in ('test "$BUILD_LINUX" = success', 'test "$EXECUTE" = success'):
            self.assertIn(needed, final)


if __name__ == "__main__":
    unittest.main()
