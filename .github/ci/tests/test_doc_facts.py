"""Facts the documentation states that the code decides (audit pass 5).

The E2E manifest row in CrossPlatformTesting.md said 22 reports while
validate_manifest.py required 36; the Android dynamic-linking command in the
developer guides used CMAKE_PREFIX_PATH, which the NDK toolchain re-roots
(the same guides say to pass GGPO_DIR); and the guides put the RPM's
libraries in /usr/lib, where the RPM installs into /usr/lib64."""

import pathlib
import re
import sys
import unittest

ROOT = pathlib.Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT / "tests" / "e2e"))

import validate_manifest  # noqa: E402
from run_matrix import generate_matrix, validate_matrix  # noqa: E402

GUIDES = (ROOT / "doc" / "DeveloperGuide.md", ROOT / "doc" / "DeveloperGuide.ja.md")


def manifest_counts():
    base = len(validate_matrix(generate_matrix()))
    generic = (base + len(validate_manifest.MINGW_SCENARIOS) +
               len(validate_manifest.ANDROID_SMOKE_SCENARIOS) +
               len(validate_manifest.MACOS_SCENARIOS))
    vectorwar = (base + len(validate_manifest.ANDROID_VECTORWAR_SCENARIOS) +
                 len(validate_manifest.MACOS_SCENARIOS))
    return generic, vectorwar


class ManifestCount(unittest.TestCase):
    def test_counts_match_the_validator(self):
        generic, vectorwar = manifest_counts()
        text = (ROOT / "doc" / "architecture" / "CrossPlatformTesting.md").read_text(encoding="utf-8")
        row = re.search(r"^\| `e2e-complete-manifest` \| Exactly (\d+) passing scenario "
                        r"reports: (\d+) generic, (\d+) Vector War", text, re.M)
        self.assertIsNotNone(row, "the manifest row states its counts")
        self.assertEqual(tuple(int(n) for n in row.groups()),
                         (generic + vectorwar, generic, vectorwar))

    def test_the_counts_cover_every_expected_report(self):
        # The sum above follows build_manifest's expected set.
        with self.assertRaises(ValueError) as raised:
            validate_manifest.build_manifest(ROOT / "nonexistent-evidence")
        expected = re.search(r"expected=(\[.*?\]), actual", str(raised.exception)).group(1)
        self.assertEqual(expected.count("('"), sum(manifest_counts()))


class DeveloperGuides(unittest.TestCase):
    def test_android_cmake_commands_pass_ggpo_dir(self):
        for guide in GUIDES:
            text = guide.read_text(encoding="utf-8")
            blocks = re.findall(r"```bash\n(.*?)```", text, re.S)
            android = [b for b in blocks if "android.toolchain.cmake" in b and
                       "cmake --install" not in b]
            self.assertTrue(android, f"{guide.name} has an Android consumer command")
            for block in android:
                self.assertNotIn("CMAKE_PREFIX_PATH", block, guide.name)
                self.assertIn("/lib/cmake/GGPO", block, guide.name)

    def test_rpm_libdir_is_lib64(self):
        for guide in GUIDES:
            text = guide.read_text(encoding="utf-8")
            paragraph = re.search(r"`ggpo-sdk`.*?(?:\n\n|\Z)", text, re.S).group(0)
            self.assertIn("/usr/lib64", paragraph, guide.name)


if __name__ == "__main__":
    unittest.main()
