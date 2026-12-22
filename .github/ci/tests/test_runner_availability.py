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



class PublicGame(unittest.TestCase):
    """The public multi-platform game: one four-player match. The shapes are
    from run 50985546439 (attempt 1): "Play as macos" was never acquired
    (job 157404517468) and the other three players failed waiting for it."""

    PREFIX = "Qualify the deployed multi-platform game / "

    def jobs(self, prefix=PREFIX, macos_play=None, **conclusions):
        names = {"probe": ("Resolve DDNS and probe the public lobby", "ubuntu-24.04"),
                 "build_linux": ("Build Linux Vector War peer", "ubuntu-24.04"),
                 "build_windows": ("Build Windows MSVC Vector War peer", "windows-2022"),
                 "build_android": ("Build Android Vector War peer", "ubuntu-24.04"),
                 "build_macos": ("Build macOS Vector War peer", "macos-15"),
                 "play_linux": ("Play as linux", "ubuntu-24.04"),
                 "play_windows": ("Play as windows", "windows-2022"),
                 "play_android": ("Play as android", "ubuntu-24.04")}
        result = [job(prefix + name, conclusions.get(key, "success"), label)
                  for key, (name, label) in names.items()]
        result.append(macos_play or unacquired(prefix + "Play as macos"))
        return result

    def run_50985546439(self, prefix=PREFIX):
        return self.jobs(prefix, play_linux="failure", play_windows="failure",
                         play_android="failure")

    def test_macos_player_without_runner_excuses_the_match(self):
        ok, excused, genuine, pairs = r.assess(self.run_50985546439(), "game")
        self.assertTrue(ok)
        self.assertEqual(genuine, [])
        self.assertEqual(excused, sorted(self.PREFIX + "Play as " + p
                                         for p in ("linux", "windows", "android", "macos")))
        self.assertEqual(pairs, [])

    def test_names_without_the_caller_prefix(self):
        # A manual dispatch of the game workflow runs it on its own.
        ok, excused, _, _ = r.assess(self.run_50985546439(prefix=""), "game")
        self.assertTrue(ok)
        self.assertEqual(len(excused), 4)

    def test_macos_player_that_ran_and_failed_still_fails(self):
        jobs = self.jobs(macos_play=job(self.PREFIX + "Play as macos", "failure"),
                         play_linux="failure", play_windows="failure", play_android="failure")
        ok, excused, genuine, _ = r.assess(jobs, "game")
        self.assertFalse(ok)
        self.assertEqual(excused, [])
        self.assertEqual(len(genuine), 4)

    def test_macos_build_without_runner_excuses_the_skipped_players(self):
        jobs = [j for j in self.jobs(play_linux="skipped", play_windows="skipped",
                                     play_android="skipped",
                                     macos_play=job(self.PREFIX + "Play as macos", "skipped"))
                if not j["name"].endswith("Build macOS Vector War peer")]
        jobs.append(unacquired(self.PREFIX + "Build macOS Vector War peer"))
        ok, excused, genuine, _ = r.assess(jobs, "game")
        self.assertTrue(ok, genuine)
        self.assertEqual(len(excused), 5)

    def test_other_builds_are_never_excused(self):
        jobs = self.jobs(build_linux="failure", play_linux="skipped",
                         play_windows="failure", play_android="failure")
        ok, _, genuine, _ = r.assess(jobs, "game")
        self.assertFalse(ok)
        self.assertEqual(genuine, [self.PREFIX + "Build Linux Vector War peer: failure"])

    def test_a_failed_validation_is_never_excused(self):
        # In Infrastructure the game's own final job is one of the jobs read.
        jobs = self.run_50985546439() + [
            job(self.PREFIX + "Complete public multi-platform game", "failure", "ubuntu-24.04")]
        ok, _, genuine, _ = r.assess(jobs, "game")
        self.assertFalse(ok)
        self.assertEqual(genuine, [self.PREFIX + "Complete public multi-platform game: failure"])

    def test_the_running_final_job_is_ignored(self):
        jobs = self.run_50985546439() + [
            job(self.PREFIX + "Complete public multi-platform game", None, "ubuntu-24.04")]
        self.assertTrue(r.assess(jobs, "game")[0])

    def test_jobs_outside_the_game_are_not_read(self):
        jobs = self.run_50985546439() + [
            job("Apply real infrastructure / Matchmaking server apply", "failure", "ubuntu-24.04"),
            unacquired("macOS universal build")]
        ok, excused, genuine, _ = r.assess(jobs, "game")
        self.assertTrue(ok)
        self.assertEqual(genuine, [])
        self.assertNotIn("macOS universal build", excused)

    def test_a_game_that_was_not_played_for_another_reason_passes(self):
        # Optional mode with no server: preflight skips every later job.
        jobs = [dict(j, conclusion="skipped") for j in self.jobs(
            macos_play=job(self.PREFIX + "Play as macos", "skipped")) if "Resolve" not in j["name"]]
        ok, excused, genuine, _ = r.assess(jobs, "game")
        self.assertTrue(ok)
        self.assertEqual((excused, genuine), ([], []))

    def test_unannotated_cancellation_follows_the_run_state(self):
        bare = dict(unacquired(self.PREFIX + "Play as macos"), annotations=[])
        jobs = self.jobs(macos_play=bare, play_linux="failure", play_windows="failure",
                         play_android="failure")
        self.assertTrue(r.assess(jobs, "game", run_cancelled=False)[0])
        self.assertFalse(r.assess(jobs, "game", run_cancelled=True)[0])

    def test_main_accepts_the_game_scope(self):
        env = {"GITHUB_REPOSITORY": "o/r", "GITHUB_TOKEN": "x", "GITHUB_RUN_ID": "1"}
        out = io.StringIO()
        with mock.patch.dict("os.environ", env, clear=True), \
                mock.patch.object(r, "fetch_jobs", return_value=self.run_50985546439()), \
                mock.patch("sys.stdout", out):
            self.assertEqual(r.main(["--scope", "game"]), 0)
        self.assertIn("macOS not qualified", out.getvalue())


class PublicGameWorkflows(unittest.TestCase):
    """The game's final job and Infrastructure's both consult the script."""

    def read(self, name):
        root = pathlib.Path(__file__).resolve().parents[2]
        return (root / "workflows" / name).read_text(encoding="utf-8")

    def test_game_final_job(self):
        text = self.read("public-multiplatform-game.yml")
        self.assertIn("checks: read", text[:text.index("jobs:")])
        final = text[text.index("name: Complete public multi-platform game"):]
        self.assertIn("runner_availability.py --scope game", final)
        self.assertIn("RUN_CANCELLED: ${{ job.status == 'cancelled' }}", final)
        # The other platforms' builds are still required as before.
        for needed in ('test "$PREFLIGHT" = success', 'test "$BUILD_LINUX" = success',
                       'test "$BUILD_WINDOWS" = success', 'test "$BUILD_ANDROID" = success'):
            self.assertIn(needed, final)
        # The match is validated whenever it was played.
        self.assertLess(final.index("runner_availability.py --scope game"),
                        final.index("public_multiplatform_game.py validate"))

    def test_infrastructure_final_job(self):
        text = self.read("infrastructure.yml")
        call = text[text.index("name: Qualify the deployed multi-platform game"):
                    text.index("name: Complete infrastructure checks")]
        self.assertIn("checks: read", call)
        final = text[text.index("name: Complete infrastructure checks"):]
        self.assertIn("runner_availability.py --scope game", final)
        self.assertIn("checks: read", final)
        self.assertIn("RUN_CANCELLED: ${{ job.status == 'cancelled' }}", final)
        checkout = final[final.index("sparse-checkout"):final.index("- name:", final.index("sparse-checkout"))]
        self.assertIn(".github/ci", checkout)
        self.assertIn("tests/e2e", checkout)
        self.assertIn('test "$APPLY" = success', final)

if __name__ == "__main__":
    unittest.main()
