#!/usr/bin/env python3
"""A single-config configure without CMAKE_BUILD_TYPE defaults to Release.

Since 1.1.0 src/cmake/properties.cmake asks the generator whether it is
multi-config; before, it tested CMAKE_CONFIGURATION_TYPES, which the root
CMakeLists.txt always sets, so the default never applied and such builds were
unoptimized. Multi-config generators (Visual Studio, Xcode) keep no build type.

usage: default_build_type.py <cmake> <generator> <source dir> <scratch dir>
"""

import re
import shutil
import subprocess
import sys
from pathlib import Path


def main():
    cmake, generator, source, scratch = sys.argv[1:5]
    build = Path(scratch) / "default-build-type"
    shutil.rmtree(build, ignore_errors=True)
    subprocess.run([cmake, "-S", source, "-B", str(build), "-G", generator,
                    "-DGGPO_BUILD_VECTORWAR=OFF", "-DBUILD_TESTING=OFF",
                    "-DGGPO_RUN_TESTS_ON_BUILD=OFF"],
                   check=True, stdout=subprocess.DEVNULL)
    cache = (build / "CMakeCache.txt").read_text(encoding="utf-8")
    shutil.rmtree(build, ignore_errors=True)
    match = re.search(r"^CMAKE_BUILD_TYPE:[A-Z]+=(.*)$", cache, re.M)
    value = match.group(1) if match else None
    multi = generator.startswith(("Visual Studio", "Xcode", "Ninja Multi-Config"))
    expected = None if multi else "Release"
    if multi and value in (None, ""):
        value = None
    print(f"generator={generator} CMAKE_BUILD_TYPE={value!r} expected={expected!r}")
    return 0 if value == expected else 1


if __name__ == "__main__":
    sys.exit(main())
