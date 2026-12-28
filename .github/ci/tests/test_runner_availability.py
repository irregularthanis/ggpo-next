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

    def test_build_without_runner_excuses_every_pair_of_an_unexpanded_matrix(self):
        # Run 50865024688 (#43): the build got no runner, so GitHub never
        # expanded the pair matrix and reported one skipped job with the
        # template name. Every macOS pair must be excused.
        ok, excused, genuine, pairs = r.assess([
            job("Build native Linux peer", "success", "ubuntu-24.04"),
            unacquired("Build native macOS peer"),
            job("macos / ${{ matrix.fixture }} / ${{ matrix.scenario }} / role ${{ matrix.role }}",
                "skipped", runner=False),
        ], "e2e", run_cancelled=False)
        self.assertTrue(ok, genuine)
        self.assertEqual(excused, ["Build native macOS peer"])
        self.assertEqual(set(pairs), r.E2E_MACOS_PAIRS)
        self.assertEqual(len(pairs), 14)

    def test_a_build_that_got_a_runner_and_failed_still_fails(self):
        # The same unexpanded matrix, but the build ran: nothing is excused,
        # so validate_manifest still needs a report from every macOS pair.
        for conclusion in ("failure", "cancelled"):
            ok, excused, genuine, pairs = r.assess([
                job("Build native macOS peer", conclusion),
                job("macos / ${{ matrix.fixture }} / ${{ matrix.scenario }} / role ${{ matrix.role }}",
                    "skipped", runner=False),
            ], "e2e", run_cancelled=False)
            self.assertFalse(ok, conclusion)
            self.assertEqual(excused, [])
            self.assertEqual(genuine, [f"Build native macOS peer: {conclusion}"])
            self.assertEqual(pairs, [])

    def test_the_excused_pairs_satisfy_the_manifest(self):
        # The same run end to end: with every non-macOS report present and the
        # pairs written by --pairs-out, validate_manifest passes and records
        # all 14 macOS pairs as excused.
        sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[3] / "tests" / "e2e"))
        import tempfile
        from validate_manifest import build_manifest
        _, _, _, pairs = r.assess([
            unacquired("Build native macOS peer"),
            job("macos / ${{ matrix.fixture }} / ${{ matrix.scenario }} / role ${{ matrix.role }}",
                "skipped", runner=False),
        ], "e2e", run_cancelled=False)
        from run_matrix import generate_matrix, validate_matrix
        import validate_manifest as v
        base = [item["scenario"] for item in validate_matrix(generate_matrix())]
        present = ({("smoke", s) for s in base} | {("vectorwar", f"vectorwar-{s}") for s in base} |
                   {("smoke", s) for s in v.MINGW_SCENARIOS} |
                   {("smoke", s) for s in v.ANDROID_SMOKE_SCENARIOS} |
                   {("vectorwar", f"vectorwar-{s}") for s in v.ANDROID_VECTORWAR_SCENARIOS})
        with tempfile.TemporaryDirectory() as root:
            for index, (fixture, scenario) in enumerate(sorted(present)):
                folder = pathlib.Path(root) / str(index)
                folder.mkdir()
                (folder / "report.json").write_text(json.dumps(
                    {"fixture": fixture, "scenario": scenario, "result": "pass"}))
            manifest = build_manifest(root, pairs)
        self.assertEqual(manifest["result"], "pass")
        self.assertEqual(set(map(tuple, manifest["excused_no_macos_runner"])), r.E2E_MACOS_PAIRS)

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


class UnannotatedCancellation(unittest.TestCase):
    """Run 50642617324 (#48): GitHub cancelled two macOS roles with no runner,
    no steps and no "not acquired" annotation; their Linux partners failed
    after the 20-minute wait. The run itself was not cancelled."""

    JOBS = [
        job("Build native macOS peer", "success"),
        job("macos / smoke / linux-macos / role 1", "failure", label="ubuntu-24.04"),
        job("macos / smoke / linux-macos / role 2", "cancelled", runner=False),
        job("macos / smoke / macos-linux / role 1", "cancelled", runner=False),
        job("macos / smoke / macos-linux / role 2", "failure", label="ubuntu-24.04"),
        job("macos / smoke / macos-macos / role 1", "success"),
    ]

    def test_excused_when_the_run_was_not_cancelled(self):
        ok, excused, genuine, pairs = r.assess(self.JOBS, "e2e", run_cancelled=False)
        self.assertTrue(ok, genuine)
        self.assertEqual(pairs, [("smoke", "linux-macos"), ("smoke", "macos-linux")])
        self.assertEqual(len(excused), 4)

    def test_still_fails_when_the_run_was_cancelled(self):
        ok, _, genuine, _ = r.assess(self.JOBS, "e2e", run_cancelled=True)
        self.assertFalse(ok)
        self.assertIn("macos / smoke / linux-macos / role 2: cancelled", genuine)

    def test_default_keeps_requiring_the_annotation(self):
        self.assertFalse(r.assess(self.JOBS, "e2e")[0])

    def test_unannotated_failure_without_runner_is_not_excused(self):
        # Only a cancellation by GitHub is excused without the annotation.
        ok, _, genuine, _ = r.assess([
            job("macOS universal build", "failure", runner=False),
        ], "macos", run_cancelled=False)
        self.assertFalse(ok)
        self.assertEqual(genuine, ["macOS universal build: failure"])

    def test_unannotated_non_macos_job_is_not_excused(self):
        ok, _, _, _ = r.assess([
            job("Linux build", "cancelled", label="ubuntu-24.04", runner=False),
        ], "macos", run_cancelled=False)
        self.assertFalse(ok)

    def test_macos_scope_build_without_runner(self):
        ok, excused, _, _ = r.assess([
            job("macOS universal build", "cancelled", runner=False),
            job("macOS tests (macos-15)", "skipped"),
        ], "macos", run_cancelled=False)
        self.assertTrue(ok)
        self.assertEqual(excused, ["macOS tests (macos-15)", "macOS universal build"])


class ShrinkingPages(unittest.TestCase):
    """Run 50642617324: the jobs list answered 502 at 100 per page, every
    time, while 50 and 30 worked."""

    class Transport:
        def __init__(self, failing_sizes, total=79):
            self.failing, self.total, self.paths = set(failing_sizes), total, []

        def request(self, method, path, payload=None, deadline=None):
            self.paths.append(path)
            size = int(path.split("per_page=")[1].split("&")[0])
            page = int(path.rsplit("page=", 1)[1])
            if size in self.failing:
                raise r._ServerError(f"GitHub API GET {path} failed: 502")
            start = (page - 1) * size
            return {"jobs": [{"id": n} for n in range(start, min(start + size, self.total))]}

    def test_a_page_size_that_keeps_failing_is_halved(self):
        transport = self.Transport({100})
        out = io.StringIO()
        with mock.patch("sys.stdout", out):
            jobs = r.list_jobs(transport, "50642617324")
        self.assertEqual([j["id"] for j in jobs], list(range(79)))
        self.assertEqual(transport.paths[1:], [
            "/actions/runs/50642617324/jobs?filter=latest&per_page=50&page=1",
            "/actions/runs/50642617324/jobs?filter=latest&per_page=50&page=2"])
        self.assertIn("listing again with 50 jobs per page", out.getvalue())

    def test_every_size_failing_raises(self):
        with mock.patch("sys.stdout", io.StringIO()), self.assertRaises(r._ServerError):
            r.list_jobs(self.Transport({100, 50, 25}), "1")

    def test_working_api_keeps_one_request_per_page_of_100(self):
        transport = self.Transport(set(), total=150)
        self.assertEqual(len(r.list_jobs(transport, "1")), 150)
        self.assertEqual(len(transport.paths), 2)


class RunCancelledFromTheWorkflow(unittest.TestCase):
    def run_main(self, env_value):
        env = {"GITHUB_REPOSITORY": "o/r", "GITHUB_TOKEN": "x", "GITHUB_RUN_ID": "1"}
        if env_value is not None:
            env["RUN_CANCELLED"] = env_value
        with mock.patch.dict("os.environ", env, clear=True), \
                mock.patch.object(r, "fetch_jobs", return_value=UnannotatedCancellation.JOBS), \
                mock.patch("sys.stdout", io.StringIO()):
            return r.main(["--scope", "e2e"])

    def test_false_relaxes_anything_else_stays_strict(self):
        self.assertEqual(self.run_main("false"), 0)
        for value in ("true", "", None):
            with self.subTest(value=value):
                self.assertEqual(self.run_main(value), 1)

    def test_both_aggregates_pass_the_run_state(self):
        # Status functions such as cancelled() are rejected outside `if:`,
        # which made both workflow files invalid; job.status is allowed in env.
        root = pathlib.Path(__file__).resolve().parents[2] / "workflows"
        for name in ("macos-compatibility.yml", "cross-platform-e2e.yml"):
            with self.subTest(workflow=name):
                self.assertIn("RUN_CANCELLED: ${{ job.status == 'cancelled' }}",
                              (root / name).read_text(encoding="utf-8"))


CANCELLED_BY_OWNER = ["The run was canceled by @irregularthanis.",
                      "Due to capacity constraints, jobs targeting macOS arm64 runners may "
                      "experience longer queue times."]


class CancelledByHand(unittest.TestCase):
    """Since 1.1.0 a run the owner cancels by hand excuses its cancelled macOS
    jobs, with or without a runner; GitHub annotates them "The run was
    canceled by @<login>". Everything else still has to pass."""

    def test_macos_jobs_cancelled_mid_run_are_waived(self):
        ok, excused, genuine, _ = r.assess([
            job("macOS universal build", "success"),
            job("macOS tests (macos-15)", "cancelled"),           # had a runner
            job("macOS tests (macos-26)", "cancelled", runner=False),  # still queued
        ], "macos", waive_cancelled=True)
        self.assertTrue(ok, genuine)
        self.assertEqual(excused, ["macOS tests (macos-15)", "macOS tests (macos-26)"])

    def test_without_the_waiver_the_same_jobs_fail(self):
        ok, _, genuine, _ = r.assess([
            job("macOS tests (macos-15)", "cancelled"),
        ], "macos")
        self.assertFalse(ok)
        self.assertEqual(genuine, ["macOS tests (macos-15): cancelled"])

    def test_a_macos_job_that_failed_before_the_cancel_still_fails(self):
        ok, _, genuine, _ = r.assess([
            job("macOS tests (macos-15)", "failure"),
            job("macOS tests (macos-26)", "cancelled"),
        ], "macos", waive_cancelled=True)
        self.assertFalse(ok)
        self.assertEqual(genuine, ["macOS tests (macos-15): failure"])

    def test_a_cancelled_partner_of_a_macos_role_that_passed_is_not_waived(self):
        ok, _, genuine, _ = r.assess([
            job("Build native macOS peer", "success"),
            job("macos / smoke / linux-macos / role 1", "cancelled", label="ubuntu-24.04"),
            job("macos / smoke / linux-macos / role 2", "success"),
        ], "e2e", waive_cancelled=True)
        self.assertFalse(ok)
        self.assertEqual(genuine, ["macos / smoke / linux-macos / role 1: cancelled"])

    # Run 51229108503 (#85): cancelled by hand while the build waited for a
    # runner; the unexpanded test job ended cancelled with no labels.
    RUN_51229108503 = [
        job("macOS universal build", "cancelled", runner=False, annotations=CANCELLED_BY_OWNER),
        dict(job("macOS tests (${{ matrix.runner }})", "cancelled", runner=False), labels=[]),
    ]

    def test_run_51229108503_is_waived(self):
        self.assertTrue(r.cancelled_by_owner(self.RUN_51229108503, "irregularthanis"))
        ok, excused, genuine, _ = r.assess(self.RUN_51229108503, "macos", waive_cancelled=True)
        self.assertTrue(ok, genuine)
        self.assertEqual(len(excused), 2)

    def test_run_51229108503_still_fails_without_the_waiver(self):
        ok, _, genuine, _ = r.assess(self.RUN_51229108503, "macos", run_cancelled=False)
        self.assertFalse(ok)
        self.assertEqual(genuine, ["macOS tests (${{ matrix.runner }}): cancelled"])

    def test_only_the_owners_cancel_waives(self):
        other = [job("macOS universal build", "cancelled", runner=False,
                     annotations=["The run was canceled by @someone-else."])]
        self.assertFalse(r.cancelled_by_owner(other, "irregularthanis"))
        self.assertFalse(r.cancelled_by_owner([job("x", "cancelled")], "irregularthanis"))

    def test_only_githubs_whole_message_waives(self):
        # Audit pass 4: the pattern was searched anywhere in an annotation, so
        # a step that printed the phrase inside its own error counted.
        for message in ("::error::The run was canceled by @irregularthanis.",
                        "Tests failed. The run was canceled by @irregularthanis.",
                        "The run was canceled by @irregularthanis. Retrying."):
            with self.subTest(message=message):
                jobs = [job("macOS universal build", "cancelled", runner=False,
                            annotations=[message])]
                self.assertFalse(r.cancelled_by_owner(jobs, "irregularthanis"))
        for message in ("The run was canceled by @irregularthanis.",
                        "The run was cancelled by @irregularthanis"):
            with self.subTest(message=message):
                jobs = [job("macOS universal build", "cancelled", runner=False,
                            annotations=[message])]
                self.assertTrue(r.cancelled_by_owner(jobs, "irregularthanis"))

    def test_e2e_pairs_and_their_partners_are_waived(self):
        ok, excused, genuine, pairs = r.assess([
            job("Build native macOS peer", "success"),
            job("macos / smoke / linux-macos / role 1", "cancelled", label="ubuntu-24.04"),
            job("macos / smoke / linux-macos / role 2", "cancelled", runner=False),
            job("macos / smoke / macos-macos / role 1", "cancelled"),
            job("macos / smoke / macos-macos / role 2", "cancelled"),
            job("macos / smoke / macos-linux / role 1", "success"),
            job("macos / smoke / macos-linux / role 2", "success", label="ubuntu-24.04"),
        ], "e2e", waive_cancelled=True)
        self.assertTrue(ok, genuine)
        self.assertEqual(pairs, [("smoke", "linux-macos"), ("smoke", "macos-macos")])
        self.assertEqual(len(excused), 4)

    def test_a_cancelled_macos_build_waives_every_pair(self):
        ok, _, genuine, pairs = r.assess([
            job("Build native macOS peer", "cancelled"),
            job("macos / ${{ matrix.fixture }} / ${{ matrix.scenario }} / role ${{ matrix.role }}",
                "skipped", label="ubuntu-24.04", runner=False),
        ], "e2e", waive_cancelled=True)
        self.assertTrue(ok, genuine)
        self.assertEqual(set(pairs), r.E2E_MACOS_PAIRS)

    def run_main(self, canceller):
        env = {"GITHUB_REPOSITORY": "irregularthanis/ggpo-next", "GITHUB_TOKEN": "x",
               "GITHUB_RUN_ID": "1", "GITHUB_REPOSITORY_OWNER": "irregularthanis",
               "RUN_CANCELLED": "false"}
        notes = [f"The run was canceled by @{canceller}."] if canceller else []
        jobs = [job("macOS tests (macos-15)", "cancelled", annotations=notes)]
        out = io.StringIO()
        with mock.patch.dict("os.environ", env, clear=True), \
                mock.patch.object(r, "fetch_jobs", return_value=jobs), \
                mock.patch("sys.stdout", out):
            return r.main(["--scope", "macos"]), out.getvalue()

    def test_main_waives_the_owners_cancel_only(self):
        code, output = self.run_main("irregularthanis")
        self.assertEqual(code, 0)
        self.assertIn("excused (cancelled by hand): macOS tests (macos-15)", output)
        self.assertIn("cancelled by hand", output.split("macOS not qualified", 1)[1])
        for canceller in ("someone-else", None):
            with self.subTest(canceller=canceller):
                self.assertEqual(self.run_main(canceller)[0], 1)

    def test_annotations_are_read_for_cancelled_jobs_with_a_runner(self):
        class Transport:
            def __init__(self):
                self.paths = []

            def request(self, method, path):
                self.paths.append(path)
                if "/jobs?" in path:
                    return {"jobs": [{"id": 7, "name": "macOS tests (macos-15)",
                                      "conclusion": "cancelled", "runner_id": 5}]}
                return [{"message": "The run was canceled by @irregularthanis."}]

        transport = Transport()
        jobs = r.fetch_jobs(transport, "1")
        self.assertEqual(jobs[0]["annotations"], ["The run was canceled by @irregularthanis."])


class ReleasePackages(unittest.TestCase):
    """Since 1.1.0 the release's publish job excuses the two macOS packaging
    jobs the same two ways, so a tag still publishes the other platforms.
    Job names and labels as in the dry run 51440306687."""

    OTHERS = ["Linux x86-64 SDK", "Windows x64 SDK", "Windows x86 SDK",
              "Windows x64 MinGW SDK", "Windows x86 MinGW SDK", "Android SDK",
              "Android Vector War APK", "Linux x86-64 Vector War",
              "Windows x64 Vector War", "Windows x86 Vector War"]
    MACOS = ["macOS universal SDK", "macOS Vector War"]

    def others(self):
        return [job(name, "success", label="ubuntu-24.04") for name in self.OTHERS]

    def test_macos_packages_without_a_runner_are_excused(self):
        ok, excused, genuine, _ = r.assess(
            self.others() + [unacquired(name) for name in self.MACOS], "release")
        self.assertTrue(ok, genuine)
        self.assertEqual(excused, sorted(self.MACOS))

    def test_macos_packages_cancelled_by_the_owner_are_excused(self):
        jobs = self.others() + [job(name, "cancelled", runner=False, annotations=CANCELLED_BY_OWNER)
                                for name in self.MACOS]
        self.assertTrue(r.cancelled_by_owner(jobs, "irregularthanis"))
        ok, excused, genuine, _ = r.assess(jobs, "release", waive_cancelled=True)
        self.assertTrue(ok, genuine)
        self.assertEqual(excused, sorted(self.MACOS))

    def test_every_package_built_passes_with_nothing_excused(self):
        ok, excused, genuine, _ = r.assess(
            self.others() + [job(name, "success") for name in self.MACOS], "release")
        self.assertTrue(ok, genuine)
        self.assertEqual(excused, [])

    def test_a_macos_package_that_ran_and_failed_still_fails(self):
        ok, _, genuine, _ = r.assess(
            self.others() + [job("macOS universal SDK", "failure"), unacquired("macOS Vector War")],
            "release", waive_cancelled=True)
        self.assertFalse(ok)
        self.assertEqual(genuine, ["macOS universal SDK: failure"])

    def test_a_cancelled_macos_package_without_the_owners_cancel_fails(self):
        ok, _, genuine, _ = r.assess(
            self.others() + [job("macOS universal SDK", "cancelled")], "release")
        self.assertFalse(ok)
        self.assertEqual(genuine, ["macOS universal SDK: cancelled"])

    def test_another_package_cancelled_by_hand_still_fails(self):
        jobs = self.others()
        jobs[1] = job("Windows x64 SDK", "cancelled", label="windows-2022",
                      annotations=CANCELLED_BY_OWNER)
        ok, _, genuine, _ = r.assess(jobs + [unacquired(n) for n in self.MACOS],
                                     "release", waive_cancelled=True)
        self.assertFalse(ok)
        self.assertEqual(genuine, ["Windows x64 SDK: cancelled"])

    def test_another_package_without_a_runner_is_not_excused(self):
        jobs = self.others()
        jobs[0] = unacquired("Linux x86-64 SDK", label="ubuntu-24.04")
        ok, _, genuine, _ = r.assess(jobs, "release")
        self.assertFalse(ok)
        self.assertEqual(genuine, ["Linux x86-64 SDK: cancelled"])

    def run_main(self, jobs):
        env = {"GITHUB_REPOSITORY": "irregularthanis/ggpo-next", "GITHUB_TOKEN": "x",
               "GITHUB_RUN_ID": "1", "GITHUB_REPOSITORY_OWNER": "irregularthanis"}
        out = io.StringIO()
        with mock.patch.dict("os.environ", env, clear=True), \
                mock.patch.object(r, "fetch_jobs", return_value=jobs), \
                mock.patch("sys.stdout", out):
            code = r.main(["--scope", "release", "--exclude", "Publish release assets"])
        return code, out.getvalue()

    def test_main_takes_the_release_scope_and_names_the_missing_packages(self):
        publish = job("Publish release assets", None, label="ubuntu-24.04")
        code, output = self.run_main(
            self.others() + [unacquired(n) for n in self.MACOS] + [publish])
        self.assertEqual(code, 0)
        self.assertIn("excused (no macOS runner): macOS universal SDK", output)
        self.assertIn("this release has no macOS packages", output)

    def test_main_fails_when_another_package_failed(self):
        jobs = self.others()
        jobs[2] = job("Windows x86 SDK", "failure", label="windows-2022")
        code, output = self.run_main(jobs + [unacquired(n) for n in self.MACOS])
        self.assertEqual(code, 1)
        self.assertIn("failed: Windows x86 SDK: failure", output)

    def test_a_skipped_package_is_never_excused(self):
        ok, _, genuine, _ = r.assess(
            self.others() + [unacquired("macOS universal SDK"), job("macOS Vector War", "skipped")],
            "release")
        self.assertFalse(ok)
        self.assertEqual(genuine, ["macOS Vector War: skipped"])


if __name__ == "__main__":
    unittest.main()
