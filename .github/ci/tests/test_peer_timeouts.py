"""Every two-peer loopback test takes the platform's peer timeouts, which are
longer on Android (tests/CMakeLists.txt). Until 1.1.0 the schema 2 loopback
used a fixed 45 s barrier and a 90 s CTest limit on every platform."""

import pathlib
import re
import unittest

ROOT = pathlib.Path(__file__).resolve().parents[3]
TESTS = ROOT / "tests" / "CMakeLists.txt"


def registration(text, name_fragment):
    """The add_test call and set_tests_properties block for one test name."""
    add = re.search(r"add_test\(NAME [^\s)]*" + re.escape(name_fragment) + r"\b.*?\n\)",
                    text, re.S)
    props = re.search(r"set_tests_properties\([^\s)]*" + re.escape(name_fragment) +
                      r" PROPERTIES.*?\n\)", text, re.S)
    if not add or not props:
        raise AssertionError(f"{name_fragment} is not registered")
    return add.group(0), props.group(0)


class PeerTimeouts(unittest.TestCase):
    def test_schema2_loopback_uses_the_platform_timeouts(self):
        add, props = registration(TESTS.read_text(encoding="utf-8"), "_peer_schema2_loopback")
        self.assertIn("--timeout ${GGPO_PEER_PROCESS_TIMEOUT}", add)
        self.assertIn("TIMEOUT ${GGPO_PEER_CTEST_TIMEOUT}", props)


if __name__ == "__main__":
    unittest.main()
