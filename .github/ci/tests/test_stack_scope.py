"""Which pull requests get full CI (stack_scope.py).

The stack shapes mirror the embedder-support stack: #45 test/embedder-support-m0
is based on master; #47 fix/embedder-delay-increase is based on #45's branch.
"""

import io
import pathlib
import shutil
import subprocess
import sys
import tempfile
import unittest
from unittest import mock

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1]))
import stack_scope as s  # noqa: E402


class Labels:
    def __init__(self, *names, error=None):
        self.names, self.error, self.calls = names, error, []

    def request(self, method, path, payload=None, deadline=None):
        self.calls.append(path)
        if self.error:
            raise self.error
        return [{"name": n} for n in self.names]


def git_stub(exists=True, merged=False):
    def git(*args):
        if args[0] == "rev-parse":
            return subprocess.CompletedProcess(args, 0 if exists else 1)
        if args[0] == "merge-base":
            return subprocess.CompletedProcess(args, 0 if merged else 1)
        raise AssertionError(args)
    return git


class Decide(unittest.TestCase):
    def test_based_on_master_is_full_without_any_lookup(self):
        labels = Labels()
        scope, _ = s.decide("master", "master", "45", labels, git_stub())
        self.assertEqual(scope, "full")
        self.assertEqual(labels.calls, [])

    def test_stacked_pull_request_is_stacked(self):
        scope, reason = s.decide("test/embedder-support-m0", "master", "47", Labels("enhancement"),
                                 git_stub())
        self.assertEqual(scope, "stacked")
        self.assertIn("ci-full", reason)

    def test_base_merged_or_gone_is_full(self):
        # The pull request below has just merged; GitHub has not retargeted
        # this one yet, or its base branch was deleted.
        for git in (git_stub(merged=True), git_stub(exists=False)):
            with self.subTest(git=git):
                self.assertEqual(s.decide("test/embedder-support-m0", "master", "47", Labels(),
                                          git)[0], "full")

    def test_ci_full_label_is_full(self):
        labels = Labels("enhancement", "ci-full")
        self.assertEqual(s.decide("test/embedder-support-m0", "master", "47", labels,
                                  git_stub())[0], "full")
        self.assertEqual(labels.calls, ["/issues/47/labels?per_page=100"])

    def test_api_error_is_full(self):
        scope, reason = s.decide("test/embedder-support-m0", "master", "47",
                                 Labels(error=RuntimeError("HTTP 403")), git_stub())
        self.assertEqual(scope, "full")
        self.assertIn("could not check", reason)

    def test_missing_base_ref_is_full(self):
        self.assertEqual(s.decide("", "master", "47", Labels(), git_stub())[0], "full")


@unittest.skipIf(shutil.which("git") is None,
                 "needs git (the MinGW CTest environment has none; Linux, macOS and "
                 "Repository rules run it)")
class BaseMergedWithRealGit(unittest.TestCase):
    """base_merged on a real repository with origin/* refs, as checkout makes them."""

    def setUp(self):
        self.dir = tempfile.TemporaryDirectory()
        self.root = self.dir.name
        def run(*args):
            subprocess.run(["git", "-C", self.root, *args], check=True, capture_output=True)
        self.run_git = run
        run("init", "-q", "-b", "master")
        run("-c", "user.name=t", "-c", "user.email=t@t", "commit", "-q", "--allow-empty", "-m", "base")
        run("branch", "m0")
        run("checkout", "-q", "m0")
        run("-c", "user.name=t", "-c", "user.email=t@t", "commit", "-q", "--allow-empty", "-m", "m0 work")
        run("update-ref", "refs/remotes/origin/master", "master")
        run("update-ref", "refs/remotes/origin/m0", "m0")

    def tearDown(self):
        self.dir.cleanup()

    def git(self, *args):
        return subprocess.run(["git", "-C", self.root, *args], capture_output=True, text=True)

    def test_unmerged_base_is_not_merged(self):
        self.assertFalse(s.base_merged("m0", "master", self.git))

    def test_merged_base_is_merged(self):
        self.run_git("update-ref", "refs/remotes/origin/master", "m0")
        self.assertTrue(s.base_merged("m0", "master", self.git))

    def test_deleted_base_counts_as_merged(self):
        self.run_git("update-ref", "-d", "refs/remotes/origin/m0")
        self.assertTrue(s.base_merged("m0", "master", self.git))


class Main(unittest.TestCase):
    def test_prints_only_the_scope(self):
        env = {"GITHUB_REPOSITORY": "irregularthanis/ggpo-next", "GITHUB_TOKEN": "x"}
        for decision in (("stacked", "stacked on m0"), ("full", "based on master")):
            out, err = io.StringIO(), io.StringIO()
            with self.subTest(decision=decision), mock.patch.dict("os.environ", env, clear=True), \
                    mock.patch.object(s, "decide", return_value=decision), \
                    mock.patch("sys.stdout", out), mock.patch("sys.stderr", err):
                s.main(["--base-ref", "m0", "--default-branch", "master", "--pr", "47"])
            self.assertEqual(out.getvalue(), decision[0] + "\n")


class Workflows(unittest.TestCase):
    def read(self, name):
        root = pathlib.Path(__file__).resolve().parents[2]
        return (root / "workflows" / name).read_text(encoding="utf-8")

    def test_classifier_asks_on_pull_requests_and_fails_open(self):
        text = self.read("classify-changes.yml")
        run = text[text.index("run: |"):]
        self.assertIn("stack_scope.py --base-ref", run)
        self.assertIn('|| echo full)', run)
        self.assertIn('if [[ "$scope" = stacked ]]', run)
        # Manual runs are forced before the stack is considered, and area
        # routing comes after it.
        self.assertLess(run.index('"$FORCE" = true'), run.index("stack_scope.py"))
        self.assertLess(run.index("stack_scope.py"), run.index("affected_areas.py"))
        for name in ("BASE_REF: ${{ github.event.pull_request.base.ref }}",
                     "DEFAULT_BRANCH: ${{ github.event.repository.default_branch }}",
                     "PR_NUMBER: ${{ github.event.pull_request.number }}"):
            self.assertIn(name, text)

    def test_checkout_fetches_every_branch(self):
        # base_merged compares origin/<base> with origin/<default>.
        self.assertIn("fetch-depth: 0", self.read("classify-changes.yml"))

    def test_workflows_that_limit_their_token_can_read_labels(self):
        for name in ("nat-traversal.yml", "cross-platform-e2e.yml", "infrastructure.yml"):
            with self.subTest(workflow=name):
                text = self.read(name)
                top = text[:text.index("\njobs:")]
                self.assertIn("pull-requests: read", top)


if __name__ == "__main__":
    unittest.main()
