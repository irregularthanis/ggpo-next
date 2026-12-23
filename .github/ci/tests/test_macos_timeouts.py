"""Every job on a macOS runner sets timeout-minutes (audit pass 4). Before,
the macOS builds and tests took GitHub's 360-minute default, so a hung
runner held one of the account's five macOS slots for six hours."""

import pathlib
import re
import unittest

WORKFLOWS = pathlib.Path(__file__).resolve().parents[2] / "workflows"
JOB = re.compile(r"^  ([A-Za-z0-9_-]+):\n((?:(?:    .*)?\n)*)", re.M)


def macos_jobs(text):
    """(name, body) of each job whose runner, or runner matrix, is macOS."""
    jobs = text.split("\njobs:\n", 1)[1] if "\njobs:\n" in text else ""
    for match in JOB.finditer(jobs):
        name, body = match.group(1), match.group(2)
        runs_on = re.search(r"^    runs-on: (.*)$", body, re.M)
        if not runs_on:
            continue
        value = runs_on.group(1)
        if value.startswith("macos") or ("matrix" in value and re.search(r"\bmacos-\d", body)):
            yield name, body


class MacosTimeouts(unittest.TestCase):
    def test_every_macos_job_has_a_timeout(self):
        seen = 0
        for path in sorted(WORKFLOWS.glob("*.yml")):
            for name, body in macos_jobs(path.read_text(encoding="utf-8")):
                seen += 1
                with self.subTest(workflow=path.name, job=name):
                    self.assertRegex(body, r"(?m)^    timeout-minutes: \d+$")
        # The scan must find the jobs it is about (builds, tests, packages).
        self.assertGreaterEqual(seen, 10)


if __name__ == "__main__":
    unittest.main()
