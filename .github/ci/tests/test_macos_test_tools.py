"""The macOS build tree runs on other machines (#98).

macOS compatibility configures and builds once on an arm64 runner and runs
CTest on four runners, two of them Intel, whose Homebrew lives in /usr/local.
Every tool CTest's files name must therefore be a bare name found on PATH:
Python since audit pass 4, and since #98 the CMake and compilers of the build
contracts (run 51887047738: all eight failed on /opt/homebrew/bin/cmake)."""

import pathlib
import re
import unittest

ROOT = pathlib.Path(__file__).resolve().parents[3]
WORKFLOW = ROOT / ".github" / "workflows" / "macos-compatibility.yml"
TESTS = ROOT / "tests" / "CMakeLists.txt"


class MacOSTestTools(unittest.TestCase):
    def configure(self):
        text = WORKFLOW.read_text(encoding="utf-8")
        start = text.index("      - name: Configure\n")
        return text[start:text.index("      - name:", start + 1)]

    def test_the_build_passes_bare_tool_names(self):
        configure = self.configure()
        for option in ("-DPYTHON_EXECUTABLE:STRING=python3", "-DGGPO_TEST_CMAKE:STRING=cmake",
                       "-DGGPO_TEST_C_COMPILER:STRING=cc", "-DGGPO_TEST_CXX_COMPILER:STRING=c++"):
            with self.subTest(option=option):
                self.assertIn(option, configure)

    def test_the_build_contracts_use_the_variables(self):
        text = TESTS.read_text(encoding="utf-8")
        for name in ("default_build_type_contract", "cmake_${GGPO_CMAKE_SECTION}_contract"):
            with self.subTest(test=name):
                start = text.index(f"add_test(NAME {name}")
                command = text[start:text.index(")", start)]
                self.assertIn("${GGPO_TEST_CMAKE}", command)
                self.assertNotIn("${CMAKE_COMMAND}", command)
        contracts = text[text.index("add_test(NAME cmake_${GGPO_CMAKE_SECTION}_contract"):]
        contracts = contracts[:contracts.index(")")]
        self.assertIn("${GGPO_TEST_C_COMPILER} ${GGPO_TEST_CXX_COMPILER}", contracts)
        self.assertNotRegex(contracts, r"\$\{CMAKE_C(XX)?_COMPILER\}")

    def test_the_contract_section_is_registered(self):
        self.assertRegex(TESTS.read_text(encoding="utf-8"),
                         r"set\(GGPO_CMAKE_SECTIONS [^)]*\btest-tools\b")


if __name__ == "__main__":
    unittest.main()
