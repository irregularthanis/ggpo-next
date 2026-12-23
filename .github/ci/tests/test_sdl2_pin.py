"""Every download of the SDL2 source checks the same pinned release and
sha256: the macOS build script and the Android APK release job (the APK job
fetched it unchecked until 1.1.0)."""

import pathlib
import re
import unittest

ROOT = pathlib.Path(__file__).resolve().parents[3]
SCRIPT = ROOT / "scripts" / "macos" / "build_sdl2.sh"
RELEASE = ROOT / ".github" / "workflows" / "release-packages.yml"


class Sdl2Pin(unittest.TestCase):
    def test_the_apk_job_checks_the_scripts_checksum(self):
        script = SCRIPT.read_text(encoding="utf-8")
        version = re.search(r"^version=(\S+)$", script, re.M).group(1)
        sha = re.search(r"^sha256=([0-9a-f]{64})$", script, re.M).group(1)
        release = RELEASE.read_text(encoding="utf-8")
        self.assertIn(f"release-{version}/SDL2-{version}.tar.gz", release)
        self.assertRegex(release, re.escape(sha) + r"\s+\$archive\" \| sha256sum -c -")
        self.assertNotRegex(release, r"SDL2-[0-9.]+\.tar\.gz \\\s*\n\s*\| tar",
                            "an SDL2 download is piped to tar without a checksum")

    def test_every_workflow_checks_every_sdl2_download(self):
        # Until 1.1.0 only release-packages.yml was scanned, and the Android
        # workflow piped both of its downloads straight into tar.
        script = SCRIPT.read_text(encoding="utf-8")
        sha = re.search(r"^sha256=([0-9a-f]{64})$", script, re.M).group(1)
        for workflow in sorted((ROOT / ".github" / "workflows").glob("*.yml")):
            text = workflow.read_text(encoding="utf-8")
            downloads = len(re.findall(r"releases/download/release-[0-9.]+/SDL2-", text))
            if not downloads:
                continue
            with self.subTest(workflow=workflow.name):
                self.assertNotRegex(text, r"SDL2-[0-9.]+\.tar\.gz \\\s*\n\s*\| tar",
                                    "an SDL2 download is piped to tar without a checksum")
                checks = len(re.findall(re.escape(sha) + r"\s+\$archive\" \| sha256sum -c -",
                                        text))
                self.assertEqual(checks, downloads, "each SDL2 download checks the pinned sha256")


if __name__ == "__main__":
    unittest.main()
