#!/usr/bin/env python3
"""CMake behavior an embedder or a reused build directory relies on (1.1.0).

Sections (all by default, or the ones named after --):
  embed        add_subdirectory(ggpo) builds the library alone and leaves the
               parent's build type, configuration types, CTest, CPack and
               install rules as they were; GGPO::GGPO links.
  shared-libs  a changed BUILD_SHARED_LIBS resets GGPO_BUILD_SHARED/STATIC in
               an existing build directory.
  sdk-off      GGPO_BUILD_SDK=OFF builds Vector War against an installed SDK.
  python       a PYTHON_EXECUTABLE passed in (the macOS workflow passes the
               bare name python3, so the Intel test runners find their own)
               is what CTest runs; since #84 it was replaced by the absolute
               path of the build machine's Python (audit pass 4).
  embed-mt     MSVC only (audit pass 4): a parent that sets
               CMAKE_MSVC_RUNTIME_LIBRARY to the static runtime (/MT), as
               Frame Perfect's FBNeo build does, embeds static GGPO and links.
  check-deps   ggpo_check depends on every program a registered test runs.
  embed-output audit pass 5: a parent that sets CMAKE_*_OUTPUT_DIRECTORY
               finds embedded GGPO's library there in a Release build, so a
               shared GGPO.dll lands next to the parent's program. GGPO's
               per-configuration output directories replaced the parent's.
  embed-tests  audit pass 6: a parent that sets no output directories and
               turns on GGPO's tests gets the shared library and the test
               programs in one directory, so Windows finds GGPO.dll. Pass 5
               left each in its own build directory; a review of #93 adds
               RelWithDebInfo, which still kept them apart.

Each section failed on the CMake files before this change: the parent's
state was rewritten and ggpo_check joined its build; the first flavors stayed
cached; the configure failed; two test programs could still be linking when
ggpo_check started.

usage: cmake_contract.py <cmake> <generator> <platform or -> <source> <scratch>
                         [<c compiler> <c++ compiler>] [-- section ...]
The compilers apply to single-config generators only.
"""

import json
import re
import shutil
import subprocess
import sys
from pathlib import Path

SECTIONS = ("embed", "shared-libs", "sdk-off", "check-deps", "embed-mt", "python",
            "embed-output", "embed-tests", "test-tools")
failures = []


def check(condition, contract):
    if not condition:
        print(f"cmake contract failed: {contract}", file=sys.stderr)
        failures.append(contract)


class Builder:
    def __init__(self, cmake, generator, platform, cc, cxx):
        self.cmake, self.generator = cmake, generator
        self.platform = "" if platform == "-" else platform
        self.multi = generator.startswith(("Visual Studio", "Xcode",
                                           "Ninja Multi-Config"))
        self.cc, self.cxx = ("", "") if self.multi else (cc, cxx)

    def configure(self, source, build, *args, check_result=True):
        command = [self.cmake, "-S", str(source), "-B", str(build),
                   "-G", self.generator]
        if self.platform:
            command += ["-A", self.platform]
        if self.cc:
            command.append(f"-DCMAKE_C_COMPILER={self.cc}")
        if self.cxx:
            command.append(f"-DCMAKE_CXX_COMPILER={self.cxx}")
        command += list(args)
        return subprocess.run(command, check=check_result, text=True,
                              stdout=subprocess.PIPE, stderr=subprocess.STDOUT)

    def build(self, build, *targets):
        command = [self.cmake, "--build", str(build), "--config", "Release",
                   "--parallel", "2"]
        for target in targets:
            command += ["--target", target]
        subprocess.run(command, check=True, stdout=subprocess.DEVNULL)


def cache(build):
    text = (Path(build) / "CMakeCache.txt").read_text(encoding="utf-8")
    return dict(re.findall(r"^([A-Za-z0-9_]+):[A-Z]+=(.*)$", text, re.M))


# A dummy GGPO-free library so the parent has CPack and CTest state of its own.
PARENT = """cmake_minimum_required(VERSION 3.13)
project(GGPOEmbedder C CXX)
include(CTest)
set(CPACK_PACKAGE_NAME "embedder")
include(CPack)
set(GGPO_PARENT_TYPES_BEFORE "${{CMAKE_CONFIGURATION_TYPES}}")
add_subdirectory("{source}" ggpo)
if(NOT "${{CMAKE_CONFIGURATION_TYPES}}" STREQUAL "${{GGPO_PARENT_TYPES_BEFORE}}")
  message(FATAL_ERROR "GGPO changed CMAKE_CONFIGURATION_TYPES")
endif()
foreach(target ggpo_check VectorWarHeadless ggpo_public_api_contract)
  if(TARGET ${{target}})
    message(FATAL_ERROR "embedded GGPO added ${{target}}")
  endif()
endforeach()
if(NOT TARGET GGPO::GGPO)
  message(FATAL_ERROR "no GGPO::GGPO target")
endif()
add_executable(embedder main.c)
target_link_libraries(embedder PRIVATE GGPO::GGPO)
add_test(NAME embedder_runs COMMAND embedder)
"""
MAIN = """#include <ggponet.h>
int main(void) { return ggpo_idle(0, 0) == GGPO_ERRORCODE_INVALID_SESSION ? 0 : 1; }
"""


def embed(builder, source, scratch):
    parent = scratch / "embed-src"
    build = scratch / "embed-build"
    shutil.rmtree(parent, ignore_errors=True)
    shutil.rmtree(build, ignore_errors=True)
    parent.mkdir(parents=True)
    (parent / "CMakeLists.txt").write_text(
        PARENT.format(source=source.as_posix()), encoding="utf-8")
    (parent / "main.c").write_text(MAIN, encoding="utf-8")
    result = builder.configure(parent, build, check_result=False)
    check(result.returncode == 0, "a parent project configures with GGPO embedded")
    if result.returncode != 0:
        print(result.stdout[-3000:], file=sys.stderr)
        return
    values = cache(build)
    if not builder.multi:
        check(values.get("CMAKE_BUILD_TYPE", "") == "",
              "the parent's empty CMAKE_BUILD_TYPE stays empty")
    check("CMAKE_CONFIGURATION_TYPES" not in values or builder.multi,
          "GGPO adds no CMAKE_CONFIGURATION_TYPES to a single-config parent")
    cpack = (build / "CPackConfig.cmake").read_text(encoding="utf-8")
    check('CPACK_PACKAGE_NAME "embedder"' in cpack,
          "the parent's CPack package name is its own")
    installs = "".join(path.read_text(encoding="utf-8") for path in
                       build.rglob("cmake_install.cmake"))
    check("ggponet.h" not in installs, "embedded GGPO adds no install rules")
    tests = subprocess.run(["ctest", "--test-dir", str(build), "-N"],
                           text=True, stdout=subprocess.PIPE).stdout
    check("Total Tests: 1" in tests, "only the parent's own test is registered")
    builder.build(build, "embedder")
    check(True, "the parent links GGPO::GGPO")


# A parent on the static MSVC runtime; static GGPO only (BUILD_SHARED_LIBS
# OFF), so GGPO's objects and the parent's must agree on the runtime or the
# link fails (LNK2038).
PARENT_MT = """cmake_minimum_required(VERSION 3.15)
project(GGPOEmbedderMT C CXX)
set(CMAKE_MSVC_RUNTIME_LIBRARY "MultiThreaded$<$<CONFIG:Debug>:Debug>")
set(BUILD_SHARED_LIBS OFF)
add_subdirectory("{source}" ggpo)
add_executable(embedder main.c)
target_link_libraries(embedder PRIVATE GGPO::GGPO)
"""


def embed_mt(builder, source, scratch):
    parent = scratch / "embed-mt-src"
    build = scratch / "embed-mt-build"
    shutil.rmtree(parent, ignore_errors=True)
    shutil.rmtree(build, ignore_errors=True)
    parent.mkdir(parents=True)
    (parent / "CMakeLists.txt").write_text(
        PARENT_MT.format(source=source.as_posix()), encoding="utf-8")
    (parent / "main.c").write_text(MAIN, encoding="utf-8")
    builder.configure(parent, build)
    # Visual Studio projects state the runtime per target and configuration.
    runtimes = set()
    for project in (build / "ggpo").rglob("*.vcxproj"):
        runtimes.update(re.findall(r"<RuntimeLibrary>(\w+)</RuntimeLibrary>",
                                   project.read_text(encoding="utf-8")))
    check(not any(r.endswith(("DLL", "DebugDLL")) for r in runtimes),
          f"embedded GGPO uses the parent's static runtime ({sorted(runtimes)})")
    builder.build(build, "embedder")
    check(True, "a /MT parent links static GGPO")
    shutil.rmtree(build, ignore_errors=True)


# A parent with output directories of its own, embedding shared GGPO.
PARENT_OUTPUT = """cmake_minimum_required(VERSION 3.13)
project(GGPOEmbedderOutput C CXX)
set(CMAKE_RUNTIME_OUTPUT_DIRECTORY ${{CMAKE_BINARY_DIR}}/out)
set(CMAKE_LIBRARY_OUTPUT_DIRECTORY ${{CMAKE_BINARY_DIR}}/out)
set(CMAKE_ARCHIVE_OUTPUT_DIRECTORY ${{CMAKE_BINARY_DIR}}/out)
set(BUILD_SHARED_LIBS ON)
add_subdirectory("{source}" ggpo)
add_executable(embedder main.c)
target_link_libraries(embedder PRIVATE GGPO::GGPO)
"""


def embed_output(builder, source, scratch):
    parent = scratch / "embed-output-src"
    build = scratch / "embed-output-build"
    shutil.rmtree(parent, ignore_errors=True)
    shutil.rmtree(build, ignore_errors=True)
    parent.mkdir(parents=True)
    (parent / "CMakeLists.txt").write_text(
        PARENT_OUTPUT.format(source=source.as_posix()), encoding="utf-8")
    (parent / "main.c").write_text(MAIN, encoding="utf-8")
    args = [] if builder.multi else ["-DCMAKE_BUILD_TYPE=Release"]
    builder.configure(parent, build, *args)
    builder.build(build, "embedder")
    out = build / "out"
    found = sorted(path.name for path in out.rglob("*")
                   if re.match(r"(lib)?GGPO\.(dll|so|dylib)", path.name)) if out.is_dir() else []
    programs = [path for path in out.rglob("embedder*")] if out.is_dir() else []
    check(programs, "the parent's program is in its own output directory")
    check(found, "embedded shared GGPO is in the parent's output directory")
    shutil.rmtree(build, ignore_errors=True)


# A parent with no output directories of its own that turns on GGPO's tests;
# CMake writes where the shared library and a test program go (no build).
PARENT_TESTS = """cmake_minimum_required(VERSION 3.13)
project(GGPOEmbedderTests C CXX)
set(BUILD_SHARED_LIBS ON)
add_subdirectory("{source}" ggpo)
file(GENERATE OUTPUT ${{CMAKE_BINARY_DIR}}/dirs-$<CONFIG>.txt
     CONTENT "$<TARGET_FILE_DIR:GGPO_shared>\\n$<TARGET_FILE_DIR:ggpo_public_api_contract>\\n")
"""


def embed_tests(builder, source, scratch):
    parent = scratch / "embed-tests-src"
    build = scratch / "embed-tests-build"
    shutil.rmtree(parent, ignore_errors=True)
    shutil.rmtree(build, ignore_errors=True)
    parent.mkdir(parents=True)
    (parent / "CMakeLists.txt").write_text(
        PARENT_TESTS.format(source=source.as_posix()), encoding="utf-8")
    args = ["-DBUILD_TESTING=ON", "-DGGPO_BUILD_TESTS=ON", "-DGGPO_BUILD_VECTORWAR=OFF",
            "-DGGPO_RUN_TESTS_ON_BUILD=OFF"]
    if not builder.multi:
        args.append("-DCMAKE_BUILD_TYPE=Release")
    if builder.multi:
        args.append("-DCMAKE_CONFIGURATION_TYPES=Debug;Release;RelWithDebInfo")
    builder.configure(parent, build, *args)
    dirs = (build / "dirs-Release.txt").read_text(encoding="utf-8").split("\n")
    check(len(dirs) >= 2 and dirs[0] and dirs[0] == dirs[1],
          f"embedded GGPO's shared library and tests share a directory ({dirs[:2]})")
    # Review of #93: a configuration other than Debug and Release (a
    # parent's RelWithDebInfo) kept the two apart. Multi-config generators
    # list it with the others; single-config ones configure it on its own.
    if not builder.multi:
        shutil.rmtree(build, ignore_errors=True)
        builder.configure(parent, build, *(args[:-1] + ["-DCMAKE_BUILD_TYPE=RelWithDebInfo"]))
    dirs = (build / "dirs-RelWithDebInfo.txt").read_text(encoding="utf-8").split("\n")
    check(len(dirs) >= 2 and dirs[0] and dirs[0] == dirs[1],
          f"in RelWithDebInfo too ({dirs[:2]})")
    shutil.rmtree(build, ignore_errors=True)


def python(builder, source, scratch):
    build = scratch / "python"
    shutil.rmtree(build, ignore_errors=True)
    builder.configure(source, build, "-DBUILD_TESTING=ON", "-DGGPO_BUILD_VECTORWAR=OFF",
                      "-DGGPO_RUN_TESTS_ON_BUILD=OFF", "-DPYTHON_EXECUTABLE:STRING=python3")
    listed = (build / "tests" / "CTestTestfile.cmake").read_text(encoding="utf-8")
    # add_test(name "command" ...), with the name bracketed on newer CMake and,
    # for multi-config generators (Visual Studio), indented inside one
    # if(CTEST_CONFIGURATION_TYPE ...) block per configuration.
    commands = re.findall(r'^\s*add_test\((?:\[=\[[^]]*\]=\]|\S+) "([^"]+)"', listed, re.M)
    check(commands, "the CTest file lists test commands")
    pythons = {c for c in commands if re.search(r"python[0-9.]*(\.exe)?$", c, re.I)}
    check(pythons == {"python3"},
          f"CTest runs the PYTHON_EXECUTABLE passed in ({sorted(pythons)})")
    shutil.rmtree(build, ignore_errors=True)


def test_tools(builder, source, scratch):
    """The CMake and compilers passed in reach the build contracts (#98).

    The macOS workflow builds on arm64 and tests on Intel runners too; with
    the build machine's /opt/homebrew/bin/cmake baked into CTest's files every
    contract there failed (run 51887047738)."""
    build = scratch / "test-tools"
    shutil.rmtree(build, ignore_errors=True)
    builder.configure(source, build, "-DBUILD_TESTING=ON", "-DGGPO_BUILD_VECTORWAR=OFF",
                      "-DGGPO_RUN_TESTS_ON_BUILD=OFF", "-DGGPO_TEST_CMAKE:STRING=cmake",
                      "-DGGPO_TEST_C_COMPILER:STRING=cc", "-DGGPO_TEST_CXX_COMPILER:STRING=c++")
    listed = (build / "tests" / "CTestTestfile.cmake").read_text(encoding="utf-8")
    tests = {}
    for match in re.finditer(r'^\s*add_test\((?:\[=\[([^]]*)\]=\]|(\S+)) ((?:"[^"]*" ?)+)\)',
                             listed, re.M):
        tests[match.group(1) or match.group(2)] = re.findall(r'"([^"]*)"', match.group(3))
    contracts = {name: args for name, args in tests.items()
                 if name == "default_build_type_contract"
                 or re.fullmatch(r"cmake_[\w-]+_contract", name)}
    check(contracts, "the CTest file lists the build contracts")
    for name, args in sorted(contracts.items()):
        check(len(args) > 2 and args[2] == "cmake", f"{name} runs the CMake passed in ({args[2:3]})")
        if name != "default_build_type_contract":
            check(args[-4:-2] == ["cc", "c++"],
                  f"{name} builds with the compilers passed in ({args[-4:-2]})")
    shutil.rmtree(build, ignore_errors=True)


def shared_libs(builder, source, scratch):
    build = scratch / "shared-libs"
    shutil.rmtree(build, ignore_errors=True)
    base = ["-DBUILD_TESTING=OFF", "-DGGPO_BUILD_VECTORWAR=OFF"]
    builder.configure(source, build, *base, "-DBUILD_SHARED_LIBS=OFF")
    values = cache(build)
    check((values["GGPO_BUILD_SHARED"], values["GGPO_BUILD_STATIC"]) == ("OFF", "ON"),
          "BUILD_SHARED_LIBS=OFF builds static only")
    builder.configure(source, build, *base, "-DBUILD_SHARED_LIBS=ON")
    values = cache(build)
    check((values["GGPO_BUILD_SHARED"], values["GGPO_BUILD_STATIC"]) == ("ON", "OFF"),
          "switching to BUILD_SHARED_LIBS=ON builds shared only")
    builder.configure(source, build, *base, "-UBUILD_SHARED_LIBS")
    values = cache(build)
    check((values["GGPO_BUILD_SHARED"], values["GGPO_BUILD_STATIC"]) == ("ON", "ON"),
          "removing BUILD_SHARED_LIBS builds both again")
    builder.configure(source, build, *base, "-DGGPO_BUILD_STATIC=OFF")
    values = cache(build)
    check((values["GGPO_BUILD_SHARED"], values["GGPO_BUILD_STATIC"]) == ("ON", "OFF"),
          "an explicit GGPO_BUILD_STATIC=OFF stays")
    # Audit pass 4: the reset also overrides a flavor passed in the same
    # configure (the CMake comment said that flavor won); a later configure
    # changes it.
    builder.configure(source, build, *base, "-DBUILD_SHARED_LIBS=OFF",
                      "-DGGPO_BUILD_SHARED=ON")
    values = cache(build)
    check((values["GGPO_BUILD_SHARED"], values["GGPO_BUILD_STATIC"]) == ("OFF", "ON"),
          "a changed BUILD_SHARED_LIBS wins over GGPO_BUILD_SHARED in the same configure")
    builder.configure(source, build, *base, "-DGGPO_BUILD_SHARED=ON")
    values = cache(build)
    check((values["GGPO_BUILD_SHARED"], values["GGPO_BUILD_STATIC"]) == ("ON", "ON"),
          "GGPO_BUILD_SHARED=ON in a later configure stays")
    shutil.rmtree(build, ignore_errors=True)


def sdk_off(builder, source, scratch):
    sdk_build = scratch / "sdk-build"
    sdk = scratch / "sdk-install"
    app = scratch / "sdk-off"
    for path in (sdk_build, sdk, app):
        shutil.rmtree(path, ignore_errors=True)
    builder.configure(source, sdk_build, "-DBUILD_TESTING=OFF",
                      "-DGGPO_BUILD_VECTORWAR=OFF", "-DCMAKE_BUILD_TYPE=Release",
                      f"-DCMAKE_INSTALL_PREFIX={sdk.as_posix()}")
    builder.build(sdk_build)
    subprocess.run([builder.cmake, "--install", str(sdk_build), "--config", "Release"],
                   check=True, stdout=subprocess.DEVNULL)
    result = builder.configure(source, app, "-DGGPO_BUILD_SDK=OFF",
                               "-DGGPO_BUILD_VECTORWAR=ON",
                               "-DGGPO_BUILD_VECTORWAR_GUI=OFF",
                               "-DCMAKE_BUILD_TYPE=Release",
                               f"-DCMAKE_PREFIX_PATH={sdk.as_posix()}",
                               check_result=False)
    check(result.returncode == 0, "GGPO_BUILD_SDK=OFF configures Vector War")
    if result.returncode != 0:
        print(result.stdout[-3000:], file=sys.stderr)
        return
    builder.build(app, "VectorWarHeadless")
    check(True, "Vector War links the installed SDK")


def check_deps(builder, source, scratch):
    build = scratch / "check-deps"
    shutil.rmtree(build, ignore_errors=True)
    build.mkdir(parents=True)
    # Graphviz lists custom targets from CMake 3.17.
    (build / "CMakeGraphVizOptions.cmake").write_text(
        "set(GRAPHVIZ_CUSTOM_TARGETS TRUE)\n", encoding="utf-8")
    builder.configure(source, build, "-DBUILD_TESTING=ON",
                      "-DGGPO_RUN_TESTS_ON_BUILD=ON",
                      "-DGGPO_BUILD_VECTORWAR_GUI=OFF",
                      f"--graphviz={(build / 'deps.dot').as_posix()}")
    dot = (build / "deps.dot").read_text(encoding="utf-8")
    labels = dict(re.findall(r'"(node\d+)" \[ label = "([^"]+)"', dot))
    if "ggpo_check" not in labels.values():
        print("cmake contract: check-deps skipped (no custom targets in graphviz)")
        return
    check_node = next(node for node, label in labels.items() if label == "ggpo_check")
    depended = {labels[target] for source_node, target in
                re.findall(r'"(node\d+)" -> "(node\d+)"', dot)
                if source_node == check_node and target in labels}
    # Multi-config generators list test commands only for a named
    # configuration.
    show = subprocess.run(["ctest", "--test-dir", str(build), "-C", "Release",
                           "--show-only=json-v1"], check=True, text=True,
                          stdout=subprocess.PIPE).stdout
    programs = set()
    for test in json.loads(show).get("tests", []):
        for part in test.get("command", []):
            name = Path(part).name
            if name.endswith(".exe"):
                name = name[:-4]
            if name in labels.values():
                programs.add(name)
    if not programs:
        print("no test program found in ctest --show-only", file=sys.stderr)
    missing = sorted(programs - depended)
    for name in missing:
        print(f"ggpo_check does not depend on {name}", file=sys.stderr)
    check(programs and not missing, "ggpo_check depends on every test program")
    shutil.rmtree(build, ignore_errors=True)


def main():
    argv = sys.argv[1:]
    sections = list(SECTIONS)
    if "--" in argv:
        index = argv.index("--")
        sections, argv = argv[index + 1:], argv[:index]
        unknown = [name for name in sections if name not in SECTIONS]
        if unknown:
            print(f"cmake contract: unknown section {' '.join(unknown)}",
                  file=sys.stderr)
            return 2
    cmake, generator, platform, source, scratch = argv[:5]
    cc, cxx = (argv[5:7] + ["", ""])[:2]
    builder = Builder(cmake, generator, platform, cc, cxx)
    source, scratch = Path(source).resolve(), Path(scratch).resolve() / "cmake-contract"
    scratch.mkdir(parents=True, exist_ok=True)
    for name in sections:
        print(f"cmake contract: {name}", flush=True)
        try:
            {"embed": embed, "shared-libs": shared_libs, "sdk-off": sdk_off,
             "check-deps": check_deps, "embed-mt": embed_mt,
             "python": python, "embed-output": embed_output,
             "embed-tests": embed_tests, "test-tools": test_tools}[name](builder, source, scratch)
        except subprocess.CalledProcessError as error:
            print((error.stdout or "")[-3000:], file=sys.stderr)
            check(False, f"{name}: {' '.join(map(str, error.cmd[:4]))} ... failed")
    if not failures:
        print("cmake contract: pass")
    return 1 if failures else 0


if __name__ == "__main__":
    sys.exit(main())
