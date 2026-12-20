"""When a master push may skip a workflow its pull request already ran (tested_merge.py).

The API shapes mirror real responses: the artifact listing of run 50582189637
(`workflow_run` with id, head_sha, repository_id and head_repository_id), and
#61's merge d9b09e0, whose second parent 10a17a2 was the pull request's head.
"""

import io
import pathlib
import subprocess
import sys
import unittest
from unittest import mock

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1]))
import tested_merge as t  # noqa: E402

REPO_ID = 1448438598
WORKFLOW = ".github/workflows/linux-compatibility.yml"
WORKFLOW_REF = f"irregularthanis/ggpo-next/{WORKFLOW}@refs/heads/master"
MERGE = "d9b09e0802a373e43c5f0a231caed347da4e4fc6"
MASTER_BEFORE = "aba21f6288455f0259d00d9b9601b0e9799f3cc2"
PR_HEAD = "10a17a2c9b5dfc7627c37a017f12f16aa2d2fcec"
TREE = "4b825dc642cb6eb9a060e54bf8d69288fbee4904"


def artifact(run_id=50561820307, head=PR_HEAD, head_repo=REPO_ID):
    return {"name": t.ARTIFACT_PREFIX + TREE, "expired": False,
            "workflow_run": {"id": run_id, "head_sha": head, "head_branch": "fix/x",
                             "repository_id": REPO_ID, "head_repository_id": head_repo}}


def run(run_id=50561820307, path=WORKFLOW, event="pull_request", conclusion="success"):
    return {"id": run_id, "path": path, "event": event, "conclusion": conclusion,
            "html_url": f"https://github.com/irregularthanis/ggpo-next/actions/runs/{run_id}"}


def jobs(*conclusions):
    names = ("changes / classify", "Linux gcc", "Linux clang", "Complete Linux compatibility")
    return {"jobs": [{"name": n, "conclusion": c} for n, c in zip(names, conclusions)]}


ALL_GREEN = ("success",) * 4


class FakeTransport:
    def __init__(self, artifacts, runs=None, run_jobs=None):
        self.responses = {f"/actions/artifacts?name={t.ARTIFACT_PREFIX}{TREE}&per_page=100":
                          {"artifacts": artifacts}}
        for item in runs or ():
            self.responses[f"/actions/runs/{item['id']}"] = item
        for run_id, data in (run_jobs or {}).items():
            self.responses[f"/actions/runs/{run_id}/jobs?filter=latest&per_page=100&page=1"] = data
        self.calls = []

    def request(self, method, path, payload=None, deadline=None):
        self.calls.append(path)
        return self.responses[path]


def green(**overrides):
    return FakeTransport([artifact()], [run(**overrides)], {50561820307: jobs(*ALL_GREEN)})


class AlreadyTested(unittest.TestCase):
    def test_full_green_pull_request_run_on_the_same_tree_skips(self):
        tested, url = t.already_tested(green(), WORKFLOW, TREE, PR_HEAD)
        self.assertTrue(tested)
        self.assertIn("50561820307", url)

    def test_no_record_of_this_tree_runs(self):
        tested, reason = t.already_tested(FakeTransport([]), WORKFLOW, TREE, PR_HEAD)
        self.assertFalse(tested)
        self.assertIn("no pull-request run recorded", reason)

    def test_record_from_an_older_head_runs(self):
        # The pull request was pushed again after this run, so the run did
        # not test the head that was merged.
        transport = FakeTransport([artifact(head=MASTER_BEFORE)])
        self.assertFalse(t.already_tested(transport, WORKFLOW, TREE, PR_HEAD)[0])

    def test_record_from_a_fork_runs(self):
        transport = FakeTransport([artifact(head_repo=99)])
        tested, reason = t.already_tested(transport, WORKFLOW, TREE, PR_HEAD)
        self.assertFalse(tested)
        self.assertIn("fork", reason)

    def test_record_from_another_workflow_runs(self):
        transport = green(path=".github/workflows/macos-compatibility.yml")
        self.assertFalse(t.already_tested(transport, WORKFLOW, TREE, PR_HEAD)[0])

    def test_record_from_a_push_run_runs(self):
        self.assertFalse(t.already_tested(green(event="push"), WORKFLOW, TREE, PR_HEAD)[0])

    def test_failed_or_unfinished_run_runs(self):
        for conclusion in ("failure", "cancelled", None):
            with self.subTest(conclusion=conclusion):
                transport = green(conclusion=conclusion)
                self.assertFalse(t.already_tested(transport, WORKFLOW, TREE, PR_HEAD)[0])

    def test_run_that_skipped_or_excused_a_job_runs(self):
        # Skipped: the area was not affected on the pull request. Cancelled:
        # a macOS job excused for want of a runner. Either way that run did
        # not test everything the master push would.
        for lanes in (("success", "skipped", "skipped", "success"),
                      ("success", "success", "cancelled", "success")):
            with self.subTest(lanes=lanes):
                transport = FakeTransport([artifact()], [run()], {50561820307: jobs(*lanes)})
                tested, reason = t.already_tested(transport, WORKFLOW, TREE, PR_HEAD)
                self.assertFalse(tested)
                self.assertIn("did not run everything", reason)

    def test_any_qualifying_record_among_several_skips(self):
        transport = FakeTransport(
            [artifact(run_id=1, head=MASTER_BEFORE), artifact(run_id=2)],
            [run(run_id=2)], {2: jobs(*ALL_GREEN)})
        self.assertTrue(t.already_tested(transport, WORKFLOW, TREE, PR_HEAD)[0])


def fake_git(parents=(MASTER_BEFORE, PR_HEAD), fail=False):
    def git(*args):
        if fail:
            raise subprocess.CalledProcessError(128, ["git", *args])
        if args[0] == "rev-list":
            return " ".join((MERGE,) + tuple(parents))
        if args[0] == "rev-parse":
            assert args[1] == f"{MERGE}^{{tree}}"
            return TREE
        raise AssertionError(args)
    return git


class Decide(unittest.TestCase):
    def test_merge_commit_uses_its_second_parent_and_tree(self):
        self.assertTrue(t.decide(MERGE, WORKFLOW_REF, green(), fake_git())[0])

    def test_squash_or_direct_push_runs(self):
        tested, reason = t.decide(MERGE, WORKFLOW_REF, green(), fake_git(parents=(MASTER_BEFORE,)))
        self.assertFalse(tested)
        self.assertIn("1 parent", reason)

    def test_unreadable_workflow_ref_runs(self):
        self.assertFalse(t.decide(MERGE, "", green(), fake_git())[0])

    def test_git_or_api_error_runs(self):
        self.assertFalse(t.decide(MERGE, WORKFLOW_REF, green(), fake_git(fail=True))[0])

        class Broken:
            def request(self, *args, **kwargs):
                raise RuntimeError("rate limit reset in 900s is beyond the 60s left to wait")
        tested, reason = t.decide(MERGE, WORKFLOW_REF, Broken(), fake_git())
        self.assertFalse(tested)
        self.assertIn("could not check", reason)

    def test_workflow_path_from_the_caller_ref(self):
        self.assertEqual(t.workflow_path(WORKFLOW_REF), WORKFLOW)
        self.assertIsNone(t.workflow_path("not-a-ref"))


class Main(unittest.TestCase):
    def run_main(self, decision):
        env = {"GITHUB_REPOSITORY": "irregularthanis/ggpo-next", "GITHUB_TOKEN": "x",
               "GITHUB_WORKFLOW_REF": WORKFLOW_REF}
        out, err = io.StringIO(), io.StringIO()
        with mock.patch.dict("os.environ", env, clear=True), \
                mock.patch.object(t, "decide", return_value=decision), \
                mock.patch("sys.stdout", out), mock.patch("sys.stderr", err):
            self.assertEqual(t.main(["--sha", MERGE]), 0)
        return out.getvalue(), err.getvalue()

    def test_prints_true_only_when_tested(self):
        out, err = self.run_main((True, "https://example/run/1"))
        self.assertEqual(out, "true\n")
        self.assertIn("skipped on master", err)
        out, err = self.run_main((False, "no pull-request run recorded tree x"))
        self.assertEqual(out, "false\n")
        self.assertIn("Running everything", err)


class Workflows(unittest.TestCase):
    """The classifier records and checks trees; exactly the testing workflows opt in."""

    OPTED_IN = ("linux-compatibility.yml", "windows-compatibility.yml", "mingw-compatibility.yml",
                "android-compatibility.yml", "macos-compatibility.yml", "cross-platform-e2e.yml",
                "nat-traversal.yml")

    def read(self, name):
        root = pathlib.Path(__file__).resolve().parents[2]
        return (root / "workflows" / name).read_text(encoding="utf-8")

    def test_classifier_checks_on_push_and_records_on_pull_requests(self):
        text = self.read("classify-changes.yml")
        self.assertIn("skip-tested-merge:", text)
        self.assertIn('if [[ "$EVENT" = push && "$SKIP_TESTED_MERGE" = true ]]', text)
        self.assertIn('tested_merge.py --sha "$GITHUB_SHA" || echo false', text)
        # Forced (manual) runs are decided before the skip is considered.
        self.assertLess(text.index('"$FORCE" = true'), text.index("tested_merge.py --sha"))
        record = text[text.index("name: Record the tree this pull request tests"):]
        self.assertIn("github.event_name == 'pull_request'", record)
        self.assertIn("steps.changes.outputs.code == 'true'", record)
        self.assertIn("git rev-parse 'HEAD^{tree}'", record)
        self.assertIn("name=tested-tree-$tree", record)
        self.assertIn("actions/upload-artifact", record)

    def test_testing_workflows_opt_in_with_actions_read(self):
        for name in self.OPTED_IN:
            with self.subTest(workflow=name):
                text = self.read(name)
                self.assertIn("skip-tested-merge: true", text)
                top = text[:text.index("\njobs:")]
                if "\npermissions:" in top:
                    self.assertIn("actions: read", top)

    def test_infrastructure_does_not_opt_in(self):
        # Its master push applies and verifies the deployment.
        self.assertNotIn("skip-tested-merge", self.read("infrastructure.yml"))


if __name__ == "__main__":
    unittest.main()
