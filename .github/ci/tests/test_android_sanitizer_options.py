"""The weekly Android ASan+UBSan job fails on a UBSan finding: the workflow
sets halt_on_error for both sanitizers and tests/android/run_on_device.py
forwards ASAN_OPTIONS and UBSAN_OPTIONS to the device (since 1.1.0; before,
only GGPO_* and VW_HEADLESS_* variables reached it, so UBSan only printed)."""

import importlib.util
import pathlib
import re
import tempfile
import unittest

ROOT = pathlib.Path(__file__).resolve().parents[3]
WORKFLOW = ROOT / ".github" / "workflows" / "sanitizer-qualification.yml"
LAUNCHER = ROOT / "tests" / "android" / "run_on_device.py"


def load_launcher():
    spec = importlib.util.spec_from_file_location("run_on_device", LAUNCHER)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def job_block(text, job):
    match = re.search(rf"^  {job}:\n(.*?)(?=^  \S|\Z)", text, re.S | re.M)
    if not match:
        raise AssertionError(f"job {job} not found")
    return match.group(1)


class TestLauncherForwarding(unittest.TestCase):
    def setUp(self):
        self.launcher = load_launcher()

    def test_sanitizer_options_reach_the_device(self):
        mapped = {}
        forwarded = self.launcher.forwarded_environment(
            {"ASAN_OPTIONS": "halt_on_error=1",
             "UBSAN_OPTIONS": "halt_on_error=1:print_stacktrace=1"},
            "/data/local/tmp/ggpo/run", mapped)
        self.assertEqual(forwarded, {"ASAN_OPTIONS": "halt_on_error=1",
                                     "UBSAN_OPTIONS": "halt_on_error=1:print_stacktrace=1"})
        self.assertEqual(mapped, {})

    def test_existing_forwarding_is_unchanged(self):
        # A host path that is absolute on this OS ("/tmp/..." is not on
        # Windows, which ran this test with nothing rewritten).
        result = pathlib.Path(tempfile.gettempdir()).resolve() / "run" / "result.json"
        mapped = {}
        forwarded = self.launcher.forwarded_environment(
            {"GGPO_FAULT": "drop", "VW_HEADLESS_FRAMES": "600",
             "GGPO_RESULT_FILE": str(result),
             "GGPO_TEST_LAUNCHER": "/x/run_on_device.py", "GGPO_DEVICE_ROOT": "/data/x",
             "GGPO_LAUNCHER_LIB_DIRS": "/sdk/lib", "PATH": "/usr/bin",
             "LSAN_OPTIONS": "verbosity=1"},
            "/data/local/tmp/ggpo/run", mapped)
        self.assertEqual(forwarded, {"GGPO_FAULT": "drop", "VW_HEADLESS_FRAMES": "600",
                                     "GGPO_RESULT_FILE": "/data/local/tmp/ggpo/run/result.json"})
        self.assertEqual(mapped, {"/data/local/tmp/ggpo/run/result.json": result})


class TestAndroidJobOptions(unittest.TestCase):
    def test_the_android_job_halts_on_both_sanitizers(self):
        block = job_block(WORKFLOW.read_text(encoding="utf-8"), "android-asan")
        asan = re.search(r"^\s+ASAN_OPTIONS:\s*(\S+)$", block, re.M)
        ubsan = re.search(r"^\s+UBSAN_OPTIONS:\s*(\S+)$", block, re.M)
        self.assertIsNotNone(asan, "android-asan sets no ASAN_OPTIONS")
        self.assertIsNotNone(ubsan, "android-asan sets no UBSAN_OPTIONS")
        self.assertIn("halt_on_error=1", asan.group(1).split(":"))
        self.assertIn("halt_on_error=1", ubsan.group(1).split(":"))
        self.assertIn("print_stacktrace=1", ubsan.group(1).split(":"))
        # detect_leaks=1 aborts every process on runtimes without LeakSanitizer.
        self.assertNotIn("detect_leaks=1", asan.group(1))

    def test_job_block_finds_only_the_named_job(self):
        text = "jobs:\n  a:\n    env:\n      X: 1\n  b:\n      X: 2\n"
        self.assertIn("X: 1", job_block(text, "a"))
        self.assertNotIn("X: 2", job_block(text, "a"))


if __name__ == "__main__":
    unittest.main()
