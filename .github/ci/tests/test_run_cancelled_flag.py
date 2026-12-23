"""Both macOS aggregates decide on a cancelled run too, so a run the owner
cancelled by hand can waive its cancelled macOS jobs (CIWorkflows.md, Missing
macOS runners).

The step that calls runner_availability.py, and every step before it, runs
with always(). The script finds the cancel in GitHub's annotation "The run
was canceled by @<login>": the aggregate job starts after the cancellation,
so `cancelled()` is false there (run 51229108503 skipped a `cancelled()`
step). Until 1.1.0 those steps had no always(), so a cancelled run always
failed its required check."""

import pathlib
import re
import unittest

ROOT = pathlib.Path(__file__).resolve().parents[3]
WORKFLOWS = ROOT / ".github" / "workflows"
AGGREGATES = {"cross-platform-e2e.yml": "Complete native E2E matrix",
              "macos-compatibility.yml": "Complete macOS compatibility"}


def job_steps(text, name):
    body = text.split(f"name: {name}\n", 1)[1]
    body = re.split(r"^  [A-Za-z0-9_-]+:\n", body, maxsplit=1, flags=re.M)[0]
    steps = body.split("    steps:\n", 1)[1]
    return [s for s in re.split(r"^(?=      - )", steps, flags=re.M) if s.startswith("      - ")]


def condition(step):
    match = re.search(r"^\s+(?:- )?if: (.+)$", step, re.M)
    return match.group(1).strip() if match else ""


class CancelledRunWaiver(unittest.TestCase):
    def test_each_aggregate_decides_on_a_cancelled_run(self):
        for workflow, name in AGGREGATES.items():
            with self.subTest(workflow=workflow):
                steps = job_steps((WORKFLOWS / workflow).read_text(encoding="utf-8"), name)
                decide = next(i for i, s in enumerate(steps)
                              if "python3 .github/ci/runner_availability.py" in s)
                for step in steps[:decide + 1]:
                    with self.subTest(step=step.splitlines()[0]):
                        self.assertTrue(condition(step).startswith("always()"))

    def test_no_step_relies_on_cancelled(self):
        # cancelled() is false in a job that starts after the cancellation.
        for workflow, name in AGGREGATES.items():
            with self.subTest(workflow=workflow):
                steps = job_steps((WORKFLOWS / workflow).read_text(encoding="utf-8"), name)
                self.assertFalse([s for s in steps if "cancelled()" in condition(s)])


if __name__ == "__main__":
    unittest.main()
