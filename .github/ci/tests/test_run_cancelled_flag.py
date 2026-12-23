"""Both macOS aggregates run on a cancelled run, and a run cancelled by hand
waives its cancelled macOS jobs (CIWorkflows.md, Missing macOS runners).

Each aggregate has a step that runs only on a cancelled run (`if: cancelled()`)
and sets MACOS_CANCEL_WAIVER=true; the step that calls runner_availability.py,
and every step before it, runs on a cancelled run too. Until 1.1.0 those steps
had no always(), so a cancelled run always failed its required check."""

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
    def test_each_aggregate_notes_a_cancelled_run_before_deciding(self):
        for workflow, name in AGGREGATES.items():
            with self.subTest(workflow=workflow):
                steps = job_steps((WORKFLOWS / workflow).read_text(encoding="utf-8"), name)
                decide = next(i for i, s in enumerate(steps)
                              if "python3 .github/ci/runner_availability.py" in s)
                note = [i for i, s in enumerate(steps) if condition(s) == "cancelled()"]
                self.assertEqual(len(note), 1)
                self.assertLess(note[0], decide)
                self.assertIn('echo "MACOS_CANCEL_WAIVER=true" >> "$GITHUB_ENV"', steps[note[0]])
                for index, step in enumerate(steps[:decide + 1]):
                    if index == note[0]:
                        continue
                    with self.subTest(step=step.splitlines()[0]):
                        self.assertTrue(condition(step).startswith("always()"))


if __name__ == "__main__":
    unittest.main()
