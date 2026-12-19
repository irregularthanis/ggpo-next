"""Repository rules for agents (AGENTS.md) that can be checked mechanically.

Every planning folder is a trio: PRD.md, TECH_PLAN.md and PROGRESS.md. Trios
started on or after the rules (2026-12-19) also open with a linked table of
contents: `## Contents` is their first section. Older trios predate that rule
and are only checked for the three files.
"""

import pathlib
import re
import unittest

REPO = pathlib.Path(__file__).resolve().parents[3]
PLANNING = REPO / "doc" / "planning"
TRIO = ("PRD.md", "TECH_PLAN.md", "PROGRESS.md")
CONTENTS_REQUIRED_FROM = "2026-12-19"
FOLDER = re.compile(r"^\d{4}-\d{2}-\d{2}-[a-z0-9_]+$")


def trios():
    return sorted(path for path in PLANNING.iterdir() if path.is_dir())


class PlanningTrios(unittest.TestCase):
    def test_folders_are_dated_topics(self):
        for folder in trios():
            with self.subTest(folder=folder.name):
                self.assertRegex(folder.name, FOLDER)

    def test_every_trio_has_three_files(self):
        for folder in trios():
            for name in TRIO:
                with self.subTest(file=f"{folder.name}/{name}"):
                    self.assertTrue((folder / name).is_file())

    def test_new_trios_start_with_contents(self):
        for folder in trios():
            if folder.name[:10] < CONTENTS_REQUIRED_FROM:
                continue
            for name in TRIO:
                with self.subTest(file=f"{folder.name}/{name}"):
                    text = without_code(
                        (folder / name).read_text(encoding="utf-8"))
                    sections = re.findall(r"^## (.+)$", text, re.MULTILINE)
                    self.assertTrue(sections, "no sections")
                    self.assertEqual(sections[0].strip(), "Contents")
                    contents = text.split("## Contents", 1)[1].split("\n## ", 1)[0]
                    for section in sections[1:]:
                        self.assertIn(f"]({anchor(section)})", contents,
                                      f"contents misses {section!r}")


class AgentRules(unittest.TestCase):
    def test_agents_file_states_the_four_rules(self):
        text = (REPO / "AGENTS.md").read_text(encoding="utf-8")
        for heading in ("## 1. A planning trio", "## 2. Documentation",
                        "## 3. Tests", "## 4. ABI and API changes"):
            self.assertIn(heading, text)

    def test_agents_file_states_how_to_write_a_trio(self):
        text = (REPO / "AGENTS.md").read_text(encoding="utf-8")
        for rule in ("**Diagrams whenever possible.**",
                     "**Referenced artifacts over prose.**",
                     "**Code examples for the changes, before and after when possible.**"):
            self.assertIn(rule, text)

    def test_claude_file_imports_agents(self):
        text = (REPO / "CLAUDE.md").read_text(encoding="utf-8")
        self.assertIn("@AGENTS.md", text)


# Trios show before/after examples in fenced blocks; headings inside them
# are examples, not sections.
def without_code(text):
    return re.sub(r"(?ms)^(```|~~~).*?^\1[ \t]*$", "", text)


# GitHub's heading anchor: lowercase, punctuation dropped, spaces to hyphens.
def anchor(heading):
    slug = re.sub(r"[^\w\- ]", "", heading.strip().lower())
    return "#" + slug.replace(" ", "-")


if __name__ == "__main__":
    unittest.main()
