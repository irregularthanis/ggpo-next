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


PREFIXED = re.compile(r"add_test\(NAME\s+(\$\{GGPO_SMOKE_PREFIX\}_[A-Za-z0-9_\-]+)\s")
# Where one registration's properties end: the next CMake command that starts
# another test or block. Property values may contain parentheses (regular
# expressions), so a block cannot be cut at the first ')'.
NEXT_COMMAND = re.compile(r"\n\s*(?:add_test|set_tests_properties|add_executable|function|if|endif|set)\(")


def prefixed_tests(text):
    return PREFIXED.findall(text)


def has_labels(text, name):
    """True if a set_tests_properties for name, or an APPEND to its LABELS,
    sets labels."""
    if re.search(r"set_property\(TEST\s+" + re.escape(name) + r"\s+APPEND\s+PROPERTY\s+LABELS", text):
        return True
    for match in re.finditer(r"set_tests_properties\(", text):
        rest = text[match.end():]
        end = NEXT_COMMAND.search(rest)
        block = rest[:end.start()] if end else rest
        head, _, props = block.partition("PROPERTIES")
        if name in head.split() and "LABELS" in props:
            return True
    return False


class TestLabels(unittest.TestCase):
    def test_every_literal_test_has_labels(self):
        text = CMAKE.read_text(encoding="utf-8")
        tests = literal_tests(text)
        self.assertIn("cross_host_rendezvous_cleanup_contract", tests)
        missing = sorted(set(tests) - labelled(text))
        self.assertEqual(missing, [], "tests without LABELS: " + ", ".join(missing))

    def test_every_platform_prefixed_test_has_labels(self):
        # ${GGPO_SMOKE_PREFIX}_ tests (windows_, linux_, macos_, android_) are
        # selected with -L native/network/embedder by the macOS diagnostics and
        # by hand; peer_schema2_loopback had none until 1.1.0.
        text = CMAKE.read_text(encoding="utf-8")
        tests = prefixed_tests(text)
        self.assertIn("${GGPO_SMOKE_PREFIX}_peer_schema2_loopback", tests)
        missing = sorted(name for name in tests if not has_labels(text, name))
        self.assertEqual(missing, [], "prefixed tests without LABELS: " + ", ".join(missing))

    def test_has_labels_reads_past_parentheses_in_values(self):
        text = ('set_tests_properties(${GGPO_SMOKE_PREFIX}_x PROPERTIES\n'
                '    FAIL_REGULAR_EXPRESSION "(a|b)"\n    LABELS "native")\n'
                'add_test(NAME ${GGPO_SMOKE_PREFIX}_y COMMAND y)\n'
                'set_tests_properties(${GGPO_SMOKE_PREFIX}_y PROPERTIES TIMEOUT 9)\n'
                'add_test(NAME z COMMAND z)\nset(LABELS_NOTE "LABELS")\n'
                'set_tests_properties(\n    ${GGPO_SMOKE_PREFIX}_m\n    ${GGPO_SMOKE_PREFIX}_n\n'
                '    PROPERTIES LABELS "native")\n')
        self.assertTrue(has_labels(text, "${GGPO_SMOKE_PREFIX}_x"))
        self.assertFalse(has_labels(text, "${GGPO_SMOKE_PREFIX}_y"))
        self.assertTrue(has_labels(text, "${GGPO_SMOKE_PREFIX}_n"))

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
