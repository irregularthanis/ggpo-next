"""Release packaging pins (embedder support plan, W7).

The Linux SDK is built on Ubuntu 22.04 and audited at a glibc 2.35 ceiling
(D6); the Android SDK is built with a pinned NDK r27 LTS, records it in
TOOLCHAIN.txt and builds a consumer with it (D7). The audit's consumer mode
is exercised on a real program when the host can link one.
"""

import pathlib
import re
import shutil
import subprocess
import sys
import tempfile
import unittest

REPO = pathlib.Path(__file__).resolve().parents[3]
WORKFLOW = REPO / ".github" / "workflows" / "release-packages.yml"
RELEASE_IMAGE = REPO / "docker" / "linux-release" / "Dockerfile"
AUDIT = REPO / "scripts" / "ci" / "audit_linux_sdk.py"


def job(text, name):
    start = text.index(f"\n  {name}:\n")
    following = re.search(r"\n  [\w-]+:\n", text[start + 1:])
    return text[start:start + 1 + following.start()] if following else text[start:]


class ReleasePackaging(unittest.TestCase):
    def setUp(self):
        self.text = WORKFLOW.read_text(encoding="utf-8")

    def test_linux_release_image_is_ubuntu_22_04(self):
        image = RELEASE_IMAGE.read_text(encoding="utf-8")
        self.assertRegex(image, r"(?m)^FROM ubuntu:22\.04$")

    def test_linux_sdk_uses_release_image_and_2_35_ceiling(self):
        linux = job(self.text, "package-linux")
        self.assertIn("file: docker/linux-release/Dockerfile", linux)
        self.assertIn("--max-glibc 2.35", linux)

    def test_android_sdk_pins_ndk_r27(self):
        android = job(self.text, "package-android")
        self.assertNotIn("ANDROID_NDK_LATEST_HOME", android)
        self.assertRegex(android, r'NDK_VERSION: "27\.\d+\.\d+"')
        self.assertIn('"$stage/TOOLCHAIN.txt"', android)
        self.assertIn("verify_consumers.py --build-only", android)

    def test_mingw_sdk_installs_unzip_for_its_validation(self):
        # The x86 MSYS2 environment has no unzip unless the job installs it.
        mingw = job(self.text, "package-windows-mingw")
        if "unzip " in mingw:
            self.assertRegex(mingw, r"(?m)^\s+unzip$")

    def test_android_sdk_keeps_16_kb_pages_with_r27(self):
        # NDK r27 defaults to 4 KB LOAD alignment; the audit requires 16 KB.
        android = job(self.text, "package-android")
        self.assertIn("-DANDROID_SUPPORT_FLEXIBLE_PAGE_SIZES=ON", android)


@unittest.skipUnless(sys.platform.startswith("linux") and shutil.which("cc")
                     and shutil.which("readelf"), "needs a Linux C toolchain")
class AuditConsumers(unittest.TestCase):
    def setUp(self):
        self.work = pathlib.Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, self.work)
        (self.work / "prefix" / "lib").mkdir(parents=True)
        (self.work / "prefix" / "lib" / "libGGPO.a").write_bytes(b"!<arch>\n")
        consumers = self.work / "consumers" / "static"
        consumers.mkdir(parents=True)
        source = self.work / "main.c"
        source.write_text('#include <stdio.h>\nint main(void){puts("x");return 0;}\n')
        subprocess.run(["cc", source, "-o", consumers / "program"], check=True)

    def audit(self, ceiling):
        return subprocess.run(
            [sys.executable, AUDIT, self.work / "prefix", "--max-glibc", ceiling,
             "--consumers", self.work / "consumers"],
            text=True, stdout=subprocess.PIPE, stderr=subprocess.STDOUT)

    def test_program_within_ceiling_is_reported(self):
        result = self.audit("99.0")
        self.assertEqual(result.returncode, 0, result.stdout)
        self.assertIn('"static/program"', result.stdout)

    def test_program_above_ceiling_fails(self):
        result = self.audit("2.0")
        self.assertNotEqual(result.returncode, 0, result.stdout)
        self.assertIn("newer than 2.0", result.stdout)


if __name__ == "__main__":
    unittest.main()
