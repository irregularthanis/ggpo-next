"""The Infrastructure workflow's master push filter covers everything the
public multi-platform game builds, so the deployed game is re-qualified
whenever its code changes (CIWorkflows.md, Infrastructure). Until 1.1.0 the
filter named src/lib and Vector War only, missing the public header, the
platform adapters and the build files."""

import pathlib
import re
import unittest

ROOT = pathlib.Path(__file__).resolve().parents[3]
WORKFLOW = ROOT / ".github" / "workflows" / "infrastructure.yml"
GAME_BUILD_INPUTS = ("src/lib/**", "src/include/**", "src/platform/**", "src/cmake/**",
                     "src/CMakeLists.txt", "src/CMakeSources.cmake", "CMakeLists.txt",
                     "src/apps/vectorwar/**")


def push_paths(text):
    block = re.search(r"^  push:\n(.*?)^  \S", text, re.S | re.M)
    if not block:
        raise AssertionError("no push trigger")
    return re.findall(r'^\s+- "([^"]+)"$', block.group(1), re.M)


class InfrastructurePushPaths(unittest.TestCase):
    def test_push_filter_covers_the_game_build(self):
        paths = push_paths(WORKFLOW.read_text(encoding="utf-8"))
        missing = [p for p in GAME_BUILD_INPUTS if p not in paths]
        self.assertEqual(missing, [], "infrastructure.yml push paths miss: " + ", ".join(missing))

    def test_push_filter_covers_the_game_harness(self):
        # The public game discovers its peers and cleans up through these;
        # until 1.1.0 the filter named only public_multiplatform_game.py.
        paths = push_paths(WORKFLOW.read_text(encoding="utf-8"))
        for harness in ("tests/e2e/public_multiplatform_game.py", "tests/e2e/rendezvous.py",
                        "tests/e2e/rendezvous_cleanup.py", "tests/android/run_on_device.py"):
            with self.subTest(path=harness):
                self.assertIn(harness, paths)

    def test_push_paths_reads_only_the_push_block(self):
        text = ('on:\n  push:\n    paths:\n      - "a/**"\n'
                '  pull_request:\n    paths:\n      - "b/**"\n')
        self.assertEqual(push_paths(text), ["a/**"])


if __name__ == "__main__":
    unittest.main()
