"""Where RUN_CANCELLED is read, the step has no always(), so GitHub skips it
on a cancelled run and the flag is "false" whenever the step runs. The
workflows' comments say so since 1.1.0; until then they said it could be
true. If a step ever gains always(), this test fails and the comment and the
lenient rule must be revisited together."""

import pathlib
import re
import unittest

ROOT = pathlib.Path(__file__).resolve().parents[3]
WORKFLOWS = ROOT / ".github" / "workflows"


def steps_reading_the_flag():
    for path in sorted(WORKFLOWS.glob("*.yml")):
        text = path.read_text(encoding="utf-8")
        for step in re.split(r"^(?=      - )", text, flags=re.M):
            if step.startswith("      - ") and "RUN_CANCELLED:" in step:
                yield path.name, step


class RunCancelledFlag(unittest.TestCase):
    def test_both_aggregates_read_it(self):
        names = {name for name, _ in steps_reading_the_flag()}
        self.assertEqual(names, {"cross-platform-e2e.yml", "macos-compatibility.yml"})

    def test_no_step_reading_it_runs_on_a_cancelled_run(self):
        for name, step in steps_reading_the_flag():
            with self.subTest(workflow=name):
                header = step.split("        env:", 1)[0]
                self.assertNotRegex(header, r"always\(\)|cancelled\(\)")
                self.assertIn('Always "false" when this step runs', step)


if __name__ == "__main__":
    unittest.main()
