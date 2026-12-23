#!/usr/bin/env python3
"""Map changed paths to the CI areas they affect.

Each compatibility workflow asks whether *its* area is affected and skips its
expensive jobs otherwise; its aggregate check still reports, so required
checks never wait. Rules are ordered, most specific first, and the first
matching rule decides a path. Anything unmatched affects every area, so a new
directory can never silently skip testing. Pushes to master and manual runs
bypass this; manual runs run everything, and a master push still skips a
documentation-only diff or a tree its pull request already tested (see
classify-changes.yml).
"""

import argparse
import fnmatch
import subprocess
import sys

PLATFORMS = ("linux", "windows", "mingw", "android", "macos")
AREAS = PLATFORMS + ("e2e", "nat", "infra")
ALL = AREAS
CORE = PLATFORMS + ("e2e", "nat")

# Which area each workflow file belongs to; editing a workflow tests that area.
WORKFLOW_AREAS = {
    "android-compatibility.yml": ("android",),
    "cross-platform-e2e.yml": ("e2e",),
    "linux-compatibility.yml": ("linux",),
    "macos-compatibility.yml": ("macos",),
    "mingw-compatibility.yml": ("mingw",),
    "nat-traversal.yml": ("nat",),
    "windows-compatibility.yml": ("windows",),
    "infrastructure.yml": ("infra",),
    "deploy-matchmaking.yml": ("infra",),
    "public-multiplatform-game.yml": ("infra",),
    "sanitizer-qualification.yml": ("linux", "windows", "android"),
    # Removed in audit pass 4 (approval is a ruleset now); kept so a change
    # to that path still runs no build.
    "owner-approval.yml": (),
    # Runs itself on every pull request; no build depends on it.
    "repository-rules.yml": (),
    # Manual only; editing it needs no build.
    "macos-network-diagnostics.yml": (),
}

WIN32_FRONTEND = ("win32_*", "gdi_*", "main.cpp", "ggpo_perfmon.*", "*.rc",
                  "Resource.h", "*.ico", "targetver.h")
SDL_FRONTEND = ("sdl_*", "vw_sdl.h")

RULES = (
    # Documentation never needs a build.
    (("doc/*", "docs/*", "*.md"), ()),
    # The classifier itself and these rules: test everything, since a broken
    # rule could silently skip a workflow.
    ((".github/ci/affected_areas.py", ".github/ci/tests/test_affected_areas.py",
      ".github/workflows/classify-changes.yml"), ALL),
    # Decides whether a master push skips the workflows its pull request
    # already ran in full on the same tree.
    ((".github/ci/tested_merge.py",), ALL),
    # Decides whether a stacked pull request gets full CI.
    ((".github/ci/stack_scope.py",), ALL),
    # Decides whether a missing macOS runner excuses a failed macOS job in
    # the macOS and native E2E aggregate checks.
    ((".github/ci/runner_availability.py",), ("macos", "e2e")),
    ((".github/ci/arm32_exec.sh",), ("android",)),
    # The other repository-rule tests need no build: repository-rules.yml
    # runs all of .github/ci/tests on every pull request.
    ((".github/ci/*",), ()),
    # One adapter per OS family.
    (("src/lib/ggpo/platform_posix.cpp",), ("linux", "android", "macos", "e2e", "nat")),
    (("src/lib/ggpo/platform_windows.cpp", "src/lib/ggpo/platform_windows.h"),
     ("windows", "mingw", "e2e")),
    # Shared core, public header and build system.
    (("src/lib/*", "src/include/*", "src/cmake/*", "CMakeLists.txt",
      "src/CMakeLists.txt", "src/CMakeSources.cmake", "cmake/*"), CORE),
    (("src/platform/linux/*",), ("linux", "e2e", "nat")),
    (("src/platform/windows/*",), ("windows", "mingw", "e2e")),
    (("src/platform/android/*",), ("android", "e2e")),
    # The native E2E matrix has macOS peers built from this adapter.
    (("src/platform/apple/*",), ("macos", "e2e")),
    # Vector War frontends, then its portable core.
    (("src/apps/vectorwar/android/*",), ("android",)),
    (tuple("src/apps/vectorwar/" + p for p in WIN32_FRONTEND), ("windows",)),
    (("src/apps/vectorwar/macos/*",), ("macos",)),
    (tuple("src/apps/vectorwar/" + p for p in SDL_FRONTEND), ("linux", "android", "macos")),
    (("src/apps/vectorwar/*",), CORE),
    # Tests.
    (("tests/android/*",), ("android",)),
    (("tests/nat/*",), ("nat",)),
    (("tests/e2e/*",), CORE),
    (("tests/*",), CORE),
    # Lobby/relay server: its own workflow, NAT emulation, and the CTests
    # that start it (matchmaking_server_contract, the Vector War server start
    # and loopback, and the protocol vectors), which run on every platform.
    # Until 1.1.0 only Linux ran them on pull requests.
    (("services/matchmaking/*",), PLATFORMS + ("nat", "infra")),
    (("infra/*",), ("infra",)),
    (("docker/*", "scripts/linux/*"), ("linux", "nat")),
    (("scripts/ci/*windows*", "scripts/ci/*.ps1", "bin/*.cmd",
      "configure_windows.cmd", "appveyor.yml"), ("windows",)),
    (("scripts/ci/*linux*",), ("linux",)),
    (("scripts/macos/*",), ("macos",)),
)


def areas_for(path):
    """Return the set of areas one changed path affects."""
    if path.startswith(".github/workflows/"):
        name = path.rsplit("/", 1)[-1]
        if name in WORKFLOW_AREAS:
            return set(WORKFLOW_AREAS[name])
    for patterns, areas in RULES:
        if any(fnmatch.fnmatchcase(path, pattern) for pattern in patterns):
            return set(areas)
    return set(ALL)


def affected(paths):
    result = set()
    for path in paths:
        result |= areas_for(path)
    return result


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--area", required=True, choices=AREAS)
    parser.add_argument("--base", required=True)
    parser.add_argument("--head", required=True)
    args = parser.parse_args(argv)
    paths = subprocess.run(["git", "diff", "--name-only", args.base, args.head],
                           check=True, capture_output=True, text=True).stdout.split()
    found = affected(paths)
    print(f"{len(paths)} changed paths affect: {', '.join(sorted(found)) or 'nothing'}",
          file=sys.stderr)
    print("true" if args.area in found else "false")


if __name__ == "__main__":
    main()
