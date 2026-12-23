"""The DEB's declared glibc is compared with the library and the supported
ceiling (scripts/ci/package_linux_sdk.py, audit pass 4). Before, the
packager only checked that a libc6 dependency was present."""

import pathlib
import sys
import unittest

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[3] / "scripts" / "ci"))
import package_linux_sdk as p  # noqa: E402

DEPENDS = "libc6 (>= 2.34), libgcc-s1 (>= 3.0), libstdc++6 (>= 11)"


class DebGlibc(unittest.TestCase):
    def test_a_minimum_that_covers_the_library_passes(self):
        self.assertEqual(p.check_libc6(DEPENDS, (2, 34), (2, 35)), (2, 34))

    def test_a_minimum_below_what_the_library_needs_fails(self):
        with self.assertRaisesRegex(RuntimeError, "needs GLIBC_2.35"):
            p.check_libc6(DEPENDS, (2, 35), (2, 35))

    def test_a_minimum_above_the_supported_ceiling_fails(self):
        with self.assertRaisesRegex(RuntimeError, "above the supported 2.35"):
            p.check_libc6("libc6 (>= 2.38)", (2, 34), (2, 35))

    def test_a_missing_declaration_still_fails(self):
        with self.assertRaisesRegex(RuntimeError, "does not declare its glibc"):
            p.check_libc6("libstdc++6 (>= 11)", (2, 34), (2, 35))


if __name__ == "__main__":
    unittest.main()
