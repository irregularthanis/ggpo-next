"""Small CI checks that must be able to fail (third audit, 2026-12-22)."""

import pathlib
import re
import subprocess
import sys
import unittest

ROOT = pathlib.Path(__file__).resolve().parents[3]
WORKFLOWS = ROOT / ".github" / "workflows"


class AndroidLibraryCheck(unittest.TestCase):
    """The public game's Android peer must need only system libraries."""

    def step(self):
        text = (WORKFLOWS / "public-multiplatform-game.yml").read_text(encoding="utf-8")
        return text.split("- name: Build the x86_64 Android peer", 1)[1].split("\n      - ", 1)[0]

    def test_a_readelf_failure_is_not_swallowed(self):
        # Until 1.1.0: `readelf ... | grep ... && exit 1 || true`.
        self.assertNotIn("&& exit 1 || true", self.step())
        self.assertRegex(self.step(), r'dynamic=\$\("\$ANDROID_NDK_LATEST_HOME"\S*llvm-readelf -d')

    def run_check(self, readelf_script):
        body = "dynamic=" + self.step().split("dynamic=", 1)[1].split("install -D", 1)[0]
        body = re.sub(r'"\$ANDROID_NDK_LATEST_HOME"\S*llvm-readelf', "fake_readelf", body)
        script = (f"set -eo pipefail\nfake_readelf() {{ {readelf_script}; }}\n"
                  "cd \"$(mktemp -d)\"\n" + "\n".join(l.strip() for l in body.splitlines()))
        script = script.replace("\\\n", " ")
        return subprocess.run(["bash", "-c", script], capture_output=True, text=True).returncode

    @unittest.skipIf(sys.platform == "win32", "needs bash")
    def test_the_step_fails_and_passes_as_intended(self):
        system = "printf ' 0x1 (NEEDED) Shared library: [libc.so]\\n'"
        extra = "printf ' 0x1 (NEEDED) Shared library: [libGGPO.so]\\n'"
        self.assertEqual(self.run_check(system), 0)
        self.assertNotEqual(self.run_check(extra), 0)
        self.assertNotEqual(self.run_check("return 3"), 0)


class LinuxLanesRunTheSuiteOnce(unittest.TestCase):
    def test_the_sdk_build_does_not_also_run_tests_on_build(self):
        # Until 1.1.0 it configured GGPO_RUN_TESTS_ON_BUILD=ON and then ran
        # ctest again: every Linux lane ran the suite twice.
        text = (ROOT / "scripts" / "linux" / "build_in_container.py").read_text(encoding="utf-8")
        self.assertNotIn("-DGGPO_RUN_TESTS_ON_BUILD=ON", text)
        self.assertIn('"ctest --test-dir /out/build --output-on-failure"', text)


if __name__ == "__main__":
    unittest.main()
