"""The MinGW workflows do not ask for packages MSYS2 has removed.

MSYS2 is phasing out its MINGW64 and MINGW32 environments
(https://www.msys2.org/news/#2026-03-15-deprecating-the-mingw64-environment,
https://www.msys2.org/news/#2023-12-13-starting-to-drop-some-32-bit-packages). A removed package stops
setup-msys2 with "target not found" before anything builds, and the release job would not publish the
MinGW SDKs.
"""

import pathlib
import re
import unittest

ROOT = pathlib.Path(__file__).resolve().parents[3]
WORKFLOWS = ROOT / ".github" / "workflows"

# Package, and when CI first saw it missing.
REMOVED = {
    "mingw-w64-i686-cmake": "2026-12-29",
    "mingw-w64-i686-python": "2026-12-29",
}


def without_comments(text):
    return "\n".join("" if line.lstrip().startswith("#") else line for line in text.splitlines())


def requested_packages(text):
    """Packages of every setup-msys2 install: block and matrix tools: entry, with
    ${{ matrix.env }} replaced by each env: value of the file."""
    text = without_comments(text)
    envs = set(re.findall(r"\benv: *(x86_64|i686|ucrt-x86_64)\b", text))
    requests = [m.group(2) for m in re.finditer(r"^( *)install: >-\n((?:\1  .*\n)+)", text, re.M)]
    requests += re.findall(r"tools: *\"([^\"]+)\"", text)
    packages = set()
    for request in requests:
        variants = [request.replace("${{ matrix.env }}", env) for env in envs] if "${{ matrix.env }}" in request else [request]
        for variant in variants:
            packages.update(variant.split())
    return packages


class Msys2Packages(unittest.TestCase):
    def test_no_workflow_requests_a_removed_package(self):
        for path in sorted(WORKFLOWS.glob("*.yml")):
            with self.subTest(workflow=path.name):
                found = requested_packages(path.read_text(encoding="utf-8")) & REMOVED.keys()
                for package in sorted(found):
                    self.fail(f"{path.name} requests {package}, removed by MSYS2 ({REMOVED[package]})")

    def test_the_parser_reads_matrix_packages(self):
        # Guards the first test: a broken parser would find nothing and pass.
        for name in ("mingw-compatibility.yml", "release-packages.yml"):
            with self.subTest(workflow=name):
                packages = requested_packages((WORKFLOWS / name).read_text(encoding="utf-8"))
                self.assertIn("mingw-w64-i686-gcc", packages)
                self.assertIn("mingw-w64-ucrt-x86_64-cmake", packages)


if __name__ == "__main__":
    unittest.main()
