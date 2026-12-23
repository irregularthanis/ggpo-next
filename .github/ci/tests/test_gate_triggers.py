"""Every required check reports on every pull request (audit pass 5).

The seven "Complete ..." checks are required on master. The E2E workflow ran
only for pull requests based on master, so a stacked pull request never
reported its check, and after a retarget to master nothing ran it: GitHub
sends a retarget as `edited`, which no gate listens to. The gates must not
listen to it either, since a title or description edit sends the same event:
it would cancel running CI and report skipped (passing) required checks. A
retargeted pull request is closed and reopened instead (CIWorkflows.md)."""

import pathlib
import re
import unittest

WORKFLOWS = pathlib.Path(__file__).resolve().parents[2] / "workflows"
REQUIRED = (
    "Complete Linux compatibility", "Complete MinGW compatibility",
    "Complete Windows compatibility", "Complete Android compatibility",
    "Complete native E2E matrix", "Complete NAT traversal checks",
    "Complete macOS compatibility",
)


def gate_workflows():
    found = {}
    for path in sorted(WORKFLOWS.glob("*.yml")):
        text = path.read_text(encoding="utf-8")
        for name in REQUIRED:
            if re.search(rf"^    name: {re.escape(name)}$", text, re.M):
                found[name] = (path, text)
    return found


def pull_request_trigger(text):
    """The body of on.pull_request, or None when it is absent."""
    on = re.search(r"^on:\n((?:(?:  .*)?\n)*)", text, re.M)
    if not on:
        return None
    match = re.search(r"^  pull_request:(.*)\n((?:    .*\n)*)", on.group(1), re.M)
    if not match:
        return None
    return match.group(1) + "\n" + match.group(2)


class GateTriggers(unittest.TestCase):
    def test_every_required_check_has_a_workflow(self):
        self.assertEqual(sorted(gate_workflows()), sorted(REQUIRED))

    def test_gates_run_on_every_pull_request(self):
        for name, (path, text) in gate_workflows().items():
            trigger = pull_request_trigger(text)
            self.assertIsNotNone(trigger, f"{path.name} runs on pull requests")
            for key in ("branches", "branches-ignore", "paths", "paths-ignore"):
                self.assertNotIn(key, trigger, f"{path.name}: pull_request {key} filter")

    def test_gates_ignore_pull_request_edits(self):
        for name, (path, text) in gate_workflows().items():
            self.assertNotIn("edited", pull_request_trigger(text) or "", path.name)


if __name__ == "__main__":
    unittest.main()
