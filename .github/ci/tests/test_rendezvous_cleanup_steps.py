"""Every job that removes rendezvous deployments does so on a cancelled run
and never fails because of it (CIWorkflows.md). Until 1.1.0 the checkout
before the cleanup had no ``if: always()``, so on cancellation the cleanup ran
without the script, and a failed cleanup failed the required check."""

import pathlib
import re
import unittest

ROOT = pathlib.Path(__file__).resolve().parents[3]
WORKFLOWS = ROOT / ".github" / "workflows"
CLEANUP = "rendezvous_cleanup.py"


def jobs(text):
    """(name, body) for each job under ``jobs:``."""
    body = text.split("\njobs:\n", 1)[1]
    parts = re.split(r"^  ([A-Za-z0-9_-]+):\n", body, flags=re.M)
    return list(zip(parts[1::2], parts[2::2]))


def steps(job_body):
    """Each step's text, split at the six-space ``- `` that starts a step."""
    block = job_body.split("    steps:\n", 1)
    if len(block) < 2:
        return []
    # A chunk before the first step holds only comments.
    return [s for s in re.split(r"^(?=      - )", block[1], flags=re.M)
            if s.startswith("      - ")]


def runs_when_cancelled(step):
    return re.search(r"^\s+(- )?if: always\(\)\s*$", step, re.M) is not None


def cleanup_jobs():
    for path in sorted(WORKFLOWS.glob("*.yml")):
        for name, body in jobs(path.read_text(encoding="utf-8")):
            found = steps(body)
            for index, step in enumerate(found):
                if CLEANUP in step:
                    yield path.name, name, found[:index], step


class CleanupSteps(unittest.TestCase):
    def test_some_workflow_cleans_up(self):
        self.assertGreaterEqual(len(list(cleanup_jobs())), 2)

    def test_cleanup_and_every_step_before_it_run_when_cancelled(self):
        for workflow, job, before, step in cleanup_jobs():
            for earlier in before + [step]:
                with self.subTest(workflow=workflow, job=job, step=earlier.splitlines()[0]):
                    self.assertTrue(runs_when_cancelled(earlier))

    def test_cleanup_never_fails_the_job(self):
        for workflow, job, _, step in cleanup_jobs():
            with self.subTest(workflow=workflow, job=job):
                self.assertRegex(step, r"(?m)^\s+continue-on-error: true\s*$")

    def test_parser_sees_an_unguarded_checkout(self):
        text = ("jobs:\n  report:\n    steps:\n      - uses: actions/checkout@v4\n"
                "      - name: Clean\n        if: always()\n        run: python3 x/rendezvous_cleanup.py\n")
        (_, body), = jobs("\n" + text)
        found = steps(body)
        self.assertEqual(len(found), 2)
        self.assertFalse(runs_when_cancelled(found[0]))
        self.assertTrue(runs_when_cancelled(found[1]))


if __name__ == "__main__":
    unittest.main()
