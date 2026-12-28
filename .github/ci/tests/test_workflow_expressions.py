"""Status functions appear only in `if:` conditions.

GitHub rejects a workflow file that calls success(), failure(), cancelled()
or always() anywhere else, such as in a step's env. The rejected file runs
no jobs on the pull request, so its required check never reports and the
pull request waits forever (#68: `RUN_CANCELLED: ${{ cancelled() }}`).
"""

import pathlib
import re
import unittest

WORKFLOWS = pathlib.Path(__file__).resolve().parents[2] / "workflows"
STATUS_FUNCTION = re.compile(r"\b(success|failure|cancelled|always)\(\)")
IF_KEY = re.compile(r"^(\s*)(- )?if:\s*(.*)$")


def misplaced(text):
    """Line numbers that call a status function outside an `if:` value."""
    found = []
    block_indent = None  # indentation of an `if:` key whose value continues below
    for number, line in enumerate(text.splitlines(), 1):
        stripped = line.lstrip()
        indent = len(line) - len(stripped)
        if block_indent is not None:
            if not stripped or indent > block_indent:
                continue
            block_indent = None
        key = IF_KEY.match(line)
        if key:
            value = key.group(3)
            if value in ("", ">", ">-", "|", "|-") or value.startswith(("> ", "| ")):
                block_indent = len(key.group(1)) + (2 if key.group(2) else 0)
            continue
        code = stripped.split(" #")[0] if not stripped.startswith("#") else ""
        if STATUS_FUNCTION.search(code):
            found.append(number)
    return found


class Scanner(unittest.TestCase):
    def test_env_use_is_reported(self):
        text = "    steps:\n      - env:\n          X: ${{ cancelled() }}\n"
        self.assertEqual(misplaced(text), [3])

    def test_inline_if_is_allowed(self):
        self.assertEqual(misplaced("      - if: always()\n        run: true\n"), [])

    def test_folded_if_is_allowed(self):
        text = ("  final-report:\n    if: >-\n      always() &&\n"
                "      github.event_name != 'pull_request'\n    needs: [a]\n")
        self.assertEqual(misplaced(text), [])

    def test_use_after_a_folded_if_is_reported(self):
        text = ("    if: >-\n      always()\n    env:\n"
                "      X: ${{ failure() }}\n")
        self.assertEqual(misplaced(text), [4])

    def test_comments_are_ignored(self):
        self.assertEqual(misplaced("          # cancelled() is allowed only in `if:`\n"), [])


class Workflows(unittest.TestCase):
    def test_status_functions_only_in_if(self):
        for path in sorted(WORKFLOWS.glob("*.yml")):
            with self.subTest(workflow=path.name):
                self.assertEqual(misplaced(path.read_text(encoding="utf-8")), [])


if __name__ == "__main__":
    unittest.main()
