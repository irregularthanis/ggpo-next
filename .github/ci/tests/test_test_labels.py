"""Every test registered under a fixed name in tests/CMakeLists.txt has CTest
labels, so `ctest -L` selections (portable, native, abi, ...) cannot silently
skip it. The cross_host_* contracts had none until 1.1.0."""

import pathlib
import re
import unittest

ROOT = pathlib.Path(__file__).resolve().parents[3]
CMAKE = ROOT / "tests" / "CMakeLists.txt"


def literal_tests(text):
    return re.findall(r"add_test\(NAME\s+([A-Za-z0-9_\-]+)\s", text)


def labelled(text):
    names = set()
    for block in re.findall(r"set_tests_properties\(([^)]*)\)", text, re.S):
        head, _, props = block.partition("PROPERTIES")
        if "LABELS" in props:
            names.update(head.split())
    return names


class TestLabels(unittest.TestCase):
    def test_every_literal_test_has_labels(self):
        text = CMAKE.read_text(encoding="utf-8")
        tests = literal_tests(text)
        self.assertIn("cross_host_rendezvous_cleanup_contract", tests)
        missing = sorted(set(tests) - labelled(text))
        self.assertEqual(missing, [], "tests without LABELS: " + ", ".join(missing))

    def test_the_cross_host_contracts_are_portable(self):
        text = CMAKE.read_text(encoding="utf-8")
        for name in ("cross_host_result_contract", "cross_host_orchestration_contract",
                     "cross_host_rendezvous_contract", "cross_host_rendezvous_cleanup_contract"):
            with self.subTest(name=name):
                self.assertRegex(text, re.escape(f"set_tests_properties({name} PROPERTIES LABELS ")
                                 + r'"portable;e2e"')

    def test_the_rule_catches_a_missing_label(self):
        text = 'add_test(NAME a_contract\n  COMMAND x)\nadd_test(NAME b_contract\n  COMMAND y)\n' \
               'set_tests_properties(a_contract PROPERTIES LABELS "portable")\n'
        self.assertEqual(sorted(set(literal_tests(text)) - labelled(text)), ["b_contract"])


if __name__ == "__main__":
    unittest.main()
