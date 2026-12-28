"""The release's version, as project() in CMakeLists.txt sets it, in the
files a reader downloads by name (release PR for 1.1.0).

Until 1.1.0 the developer guides named 37 files each with a hard-coded
version, the release notes had no section for the release, and the Linux
baseline README counted the 16 exports of 1.0.0 against a 23-line manifest."""

import pathlib
import re
import unittest

ROOT = pathlib.Path(__file__).resolve().parents[3]
GUIDES = (ROOT / "doc" / "DeveloperGuide.md", ROOT / "doc" / "DeveloperGuide.ja.md")
VERSIONED = re.compile(
    r"ggpo-(\d+\.\d+\.\d+)-|libGGPO\.so\.(\d+\.\d+\.\d+)|libGGPO\.(\d+\.\d+\.\d+)\.dylib")


def project_version():
    text = (ROOT / "CMakeLists.txt").read_text(encoding="utf-8")
    return re.search(r"project\(GGPO VERSION (\d+\.\d+\.\d+)\)", text).group(1)


class GuideFileNames(unittest.TestCase):
    def test_every_versioned_file_name_is_the_project_version(self):
        version = project_version()
        for guide in GUIDES:
            found = [next(g for g in m.groups() if g)
                     for m in VERSIONED.finditer(guide.read_text(encoding="utf-8"))]
            self.assertTrue(found, guide.name)
            self.assertEqual(sorted(set(found)), [version], guide.name)


class ReleaseNotes(unittest.TestCase):
    def setUp(self):
        self.text = (ROOT / ".github" / "release-notes.md").read_text(encoding="utf-8")
        self.version = project_version()

    def test_the_notes_open_with_this_release_section(self):
        first = next(l for l in self.text.splitlines() if l.startswith("## "))
        self.assertEqual(first, f"## What changes in {self.version}")

    def test_the_upgrade_links_point_at_this_release_tag(self):
        links = re.findall(r"\]\((https://github\.com/[^)]+)\)", self.text)
        guide_links = [l for l in links if "/doc/DeveloperGuide" in l]
        self.assertEqual(len(guide_links), 2, guide_links)
        for link in guide_links:
            self.assertIn(f"/blob/v{self.version}/doc/DeveloperGuide", link)
            self.assertTrue(link.endswith("#upgrading-from-100"), link)


class LinuxBaselineReadme(unittest.TestCase):
    def test_export_count_matches_the_manifest(self):
        base = ROOT / "tests" / "baseline" / "linux"
        count = len((base / "exports.txt").read_text(encoding="utf-8").split())
        readme = (base / "README.md").read_text(encoding="utf-8")
        self.assertIn(f"the same {count} functions on every platform", readme)


if __name__ == "__main__":
    unittest.main()
