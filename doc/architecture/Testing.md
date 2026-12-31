# Testing architecture

## Contents

- [Overview](#overview)
  - [Testing sequence](#testing-sequence)
- [Platforms](#platforms)
  - [Windows with MSVC](#windows-with-msvc)
    - [MSVC: registered tests](#msvc-registered-tests)
    - [MSVC: run locally](#msvc-run-locally)
    - [MSVC: CI lanes](#msvc-ci-lanes)
    - [MSVC: frozen baseline](#msvc-frozen-baseline)
  - [Windows with MinGW-w64](#windows-with-mingw-w64)
    - [MinGW: registered tests](#mingw-registered-tests)
    - [MinGW: run locally](#mingw-run-locally)
    - [MinGW: CI lanes](#mingw-ci-lanes)
    - [MinGW: toolchain isolation](#mingw-toolchain-isolation)
  - [Linux](#linux)
    - [Linux: registered tests](#linux-registered-tests)
    - [Linux: run locally](#linux-run-locally)
    - [Linux: CI lanes](#linux-ci-lanes)
  - [macOS](#macos)
    - [macOS: registered tests](#macos-registered-tests)
    - [macOS: run locally](#macos-run-locally)
    - [macOS: CI lanes](#macos-ci-lanes)
  - [Android](#android)
    - [Android: registered tests](#android-registered-tests)
    - [Android: run locally](#android-run-locally)
    - [Android: CI lanes](#android-ci-lanes)
    - [Android: SDK audit and APK smoke](#android-sdk-audit-and-apk-smoke)
- [Common to all platforms](#common-to-all-platforms)
  - [Shared tests](#shared-tests)
  - [Coverage map](#coverage-map)
  - [Shared contracts](#shared-contracts)
  - [Validation flow](#validation-flow)
  - [Vector War two-layer contracts](#vector-war-two-layer-contracts)
  - [Vector War simulation contract](#vector-war-simulation-contract)
  - [Vector War application loopback](#vector-war-application-loopback)
  - [Shared deterministic state](#shared-deterministic-state)
  - [Deterministic SyncTest](#deterministic-synctest)
  - [Two-process loopback](#two-process-loopback)
  - [Negative peer contracts](#negative-peer-contracts)
  - [Embedder contracts](#embedder-contracts)
  - [Cross-platform E2E](#cross-platform-e2e)
  - [Public multi-platform game](#public-multi-platform-game)
  - [Matchmaking and hole punching](#matchmaking-and-hole-punching)
  - [CI gating and labels](#ci-gating-and-labels)
  - [Evidence and interpretation](#evidence-and-interpretation)
  - [Current limits and follow-ups](#current-limits-and-follow-ups)

## Overview

GGPO's tests freeze Windows compatibility while qualifying the shared core and
the Windows, Linux, MinGW, Android, and macOS platform paths. They protect public ABI,
packed protocol data, deterministic rollback, packages, and real loopback
sessions without requiring the interactive Vector War frontend.

Most contracts are written once and compiled for every platform. Each platform
adds only its adapter, launcher, loader and artifact inspection, then all
platforms meet again in the cross-platform E2E matrix.

```mermaid
flowchart TB
    subgraph COMMON["Common to all<br/>platforms"]
        direction TB
        CORE["Portable core,<br/>API and protocol<br/>contracts"]
        CONF["One platform<br/>conformance<br/>source"]
        FIX["SyncTest,<br/>peer loopback,<br/>negative<br/>contracts,<br/>Vector War<br/>fixtures"]
        LAYOUT["Frozen public<br/>layout,<br/>packet layout,<br/>16-symbol<br/>exports"]
        CONS["Installed C11 /<br/>C++98 consumers,<br/>shared and<br/>static"]
    end

    subgraph WIN["Windows adapter"]
        direction TB
        MSVC["MSVC<br/>x64, Win32,<br/>Debug<br/>frozen baseline<br/>MSVC ASan"]
        MINGW["MinGW-w64<br/>x64, x86<br/>runtime imports<br/>toolchain<br/>isolation"]
    end

    subgraph POSIX["POSIX adapter"]
        direction TB
        LINUX["Linux<br/>GCC, Clang<br/>packages,<br/>ABI ceiling<br/>ASan + UBSan"]
        ANDROID["Android<br/>3 ABIs,<br/>API 21 / 35<br/>SDK audit,<br/>APK smoke<br/>ASan + UBSan"]
        MACOS["macOS<br/>universal,<br/>built for 11,<br/>tested on 15 / 26<br/>SDK audit,<br/>.dmg smoke"]
    end

    E2E["Cross-platform<br/>E2E<br/>ordered pairs<br/>across hosts<br/>over UDP"]

    COMMON --> WIN
    COMMON --> POSIX
    WIN --> E2E
    POSIX --> E2E
```

The fixtures live under [`tests`](../../tests). Their frozen values represent
the current compatibility contract; they should not be updated merely to make a
behavior-changing refactor pass.

The [platform sections](#platforms) say what runs where and how to run it; the
[common sections](#common-to-all-platforms) describe the contracts every
platform shares.

### Testing sequence

Each stage only starts proving something once the stage before it holds, so a
failure points at the lowest broken layer. Every platform runs the same
sequence; only the tools in each box differ.

```mermaid
flowchart TB
    subgraph B["1. Build"]
        direction TB
        B1["Configure and<br/>compile GGPO,<br/>shared + static"]
        B2["Public header<br/>C11 and C++98<br/>portability<br/>gates"]
    end

    subgraph L["2. Library"]
        direction TB
        L1["Frozen public<br/>and packet<br/>layouts"]
        L2["Export manifest,<br/>dependencies,<br/>ABI ceiling"]
        L3["Installed SDK:<br/>consumers for<br/>every linkage"]
    end

    subgraph R["3. Run,<br/>in process"]
        direction TB
        R1["Portable core:<br/>queues, sync,<br/>time sync,<br/>protocol"]
        R2["Public API<br/>contract, all<br/>16 entry points"]
        R3["Platform<br/>conformance,<br/>fake and native"]
        R4["SyncTest:<br/>save, load,<br/>replay"]
    end

    subgraph N["4. Network"]
        direction TB
        N1["Two-process<br/>peer loopback<br/>over local UDP"]
        N2["Negative peer<br/>contracts"]
        N3["Cross-platform<br/>E2E, every<br/>ordered pair"]
    end

    subgraph A["5. Application"]
        direction TB
        A1["Vector War<br/>simulation and<br/>gameplay<br/>contracts"]
        A2["Native host<br/>contracts:<br/>Win32, SDL2<br/>(Linux, macOS),<br/>Android"]
        A3["Headless Vector<br/>War loopback<br/>and E2E"]
        A4["APK smoke<br/>on API 21 / 35"]
    end

    B --> L --> R --> N --> A
```

| Stage | Proves | Where it is described |
| --- | --- | --- |
| 1. Build | GGPO and the tests compile with every supported toolchain | [Platforms](#platforms) |
| 2. Library | The binaries keep the frozen ABI, exports and packaging; consumers link either flavor | [Platforms](#platforms), [coverage map](#coverage-map) |
| 3. Run | Core, API, adapter and rollback behave the same without a network | [Shared contracts](#shared-contracts), [Deterministic SyncTest](#deterministic-synctest) |
| 4. Network | Real UDP sessions converge, locally and between platforms | [Two-process loopback](#two-process-loopback), [Cross-platform E2E](#cross-platform-e2e) |
| 5. Application | A real game integration stays deterministic end to end | [Vector War contracts](#vector-war-two-layer-contracts) |

## Platforms

Every platform first has to produce compatible headers, shared/static
libraries, package metadata and consumer-visible layouts. Every lane builds
the shared and the static library together, except the Android native test
lanes, which build the static library only (`BUILD_SHARED_LIBS=OFF`; the
emulator lane builds both). CTest runs the
suite against the shared library and adds `*_static_synctest_smoke` and
`*_static_peer_loopback` against the static one. The installed-consumer step
then proves shared consumers depend on the GGPO runtime and static consumers do
not (`readelf -d` on Linux; on Windows the static programs run with the SDK's
`bin` removed from `PATH`).

| Platform | Produced artifacts | Build-level proof |
| --- | --- | --- |
| [Windows with MSVC](#windows-with-msvc) | `GGPO.dll`, import/static `.lib`, CMake package | x64/Win32 layouts, exports, frozen baseline compatibility and installed consumers |
| [Windows with MinGW-w64](#windows-with-mingw-w64) | `libGGPO.dll`, `.dll.a`, static `.a` | x86/x64 exports, no external MinGW runtime DLLs, consumers and MSVC isolation |
| [Linux](#linux) | `libGGPO.so`, static `.a`, DEB/RPM/tar SDKs | GCC/Clang builds, SONAME/glibc audit (release: Ubuntu 22.04 image, glibc 2.35 ceiling on the library and on consumers linked to it), consumers and package layout |
| [macOS](#macos) | Universal (arm64 + x86_64) `libGGPO.dylib`, static `.a` | Every slice records minimum macOS 11.0, unguarded newer APIs fail the build, Mach-O exports |
| [Android](#android) | Per-ABI `libGGPO.so`, static `.a`, CMake SDK | API-21 ceiling, ELF exports/dependencies, 16 KB alignment, consumers and cross-toolchain rejection |

Both Windows toolchains qualify and package 32-bit x86 and 64-bit x86-64
targets. MSVC names these `Win32` and `x64`; MinGW-w64 release artifacts use
`x86` and `x64`.

### Windows with MSVC

#### MSVC: registered tests

Runs every [shared test](#shared-tests) with the `windows_` prefix, plus the
tests below. DLL exports are checked in the [CI lane](#msvc-ci-lanes) with
`dumpbin` rather than as a CTest test.

| Test | Code | What it tests |
| --- | --- | --- |
| `windows_vectorwar_gui_host_contract` | [`win32_host_contract_test.cpp`](../../tests/vectorwar/win32_host_contract_test.cpp) | Real hidden Win32 window: client bounds, GDI renderer, diagnostics, the start dialog driven with synthetic input, the compiled `.rc`, and the legend drawn by GDI |
| `windows_peer_loopback_default_timer` | [`run_peer_smoke.py`](../../tests/smoke/run_peer_smoke.py), [`peer_smoke.cpp`](../../tests/smoke/peer_smoke.cpp) | Peer loopback at Windows' default ~15.6 ms timer tick (`GGPO_SMOKE_DEFAULT_TIMER=1` skips `timeBeginPeriod`), as in a game that never raises the timer resolution; every other test runs at 1 ms |

#### MSVC: run locally

From a Developer PowerShell prompt:

```powershell
cmake -S . -B build -G "Visual Studio 17 2022" -A x64
cmake --build build --config Release --parallel   # runs ggpo_check
ctest --test-dir build -C Release --output-on-failure
```

Or run the full CI lane, including install, consumers and evidence capture:

```powershell
scripts/ci/windows_compatibility_baseline.ps1 -Architecture x64 `
  -Configuration Release -Generator "Visual Studio 17 2022"
```

#### MSVC: CI lanes

[`windows_compatibility_baseline.ps1`](../../scripts/ci/windows_compatibility_baseline.ps1)
configures, builds, runs CTest, installs the SDK, builds and runs the consumer
fixtures for every installed linkage, and calls the evidence collector. GitHub
Actions runs it across this matrix:

| Architecture | Libraries | Configuration | Why |
| --- | --- | --- | --- |
| x64 | Shared and static | Release | Shipped configuration, 64-bit |
| Win32 | Shared and static | Release | Shipped configuration, 32-bit |
| x64 | Shared and static | Debug | MSVC debug runtime checks: `/RTC1`, debug heap, checked iterators |

Since 1.1.0 the x64 Release lane also builds a static SDK with
`CMAKE_MSVC_RUNTIME_LIBRARY=MultiThreaded` and links the consumers against it
with `/MT`; 1.0.0 forced `/MD`, so such a link failed with `LNK2038`.

GGPO's `ASSERT` is unconditional, so additional Debug variants compile the same
checks as Release; the scheduled MSVC AddressSanitizer lane below covers memory
errors more thoroughly than the debug runtime.

The final [Windows compatibility verifier](../../scripts/ci/verify_windows_compatibility.ps1)
builds the frozen Windows baseline and the current candidate. The packet
layout must be identical. Exports and the public layout may only grow: every
frozen line must still be present unchanged, and the new lines are listed in
the evidence (`final-comparison.json`, `additions`). It then runs both
cross-revision directions: the baseline executable with the candidate DLL and
the candidate executable with the baseline DLL.

[`sanitizer-qualification.yml`](../../.github/workflows/sanitizer-qualification.yml)
also builds static GGPO with MSVC `/fsanitize=address` on x64 and runs the full
Windows CTest suite, weekly and on demand. [`appveyor.yml`](../../appveyor.yml)
runs CTest and captures evidence for its existing x64 Windows builds.

The Windows workflow's GCC and Clang portable-header jobs (`portable-header`,
run on Linux) also compile the public C11 and C++98
consumers without linking an SDK. These remain header-portability gates.
The Clang C++ gate suppresses only `-Wextern-c-compat`: C requires the documented
one-byte `GGPOPlayer.local` placeholder while C++ retains the frozen empty-member
Windows ABI. All other pedantic diagnostics remain errors.

#### MSVC: frozen baseline

[`windows_public_layout`](../../tests/baseline/windows/public_layout.cpp) prints
and verifies consumer-visible sizes and offsets. Pointer-sized callback slots
adapt to x64 or Win32, while fixed public values must remain unchanged.

For shared builds, the evidence script runs MSVC `dumpbin /exports`, normalizes
the `ggpo_*` symbols, and records them. x64 additionally compares the result
with [`exports-x64.txt`](../../tests/baseline/windows/exports-x64.txt).

[`windows_packet_layout`](../../tests/baseline/windows/packet_layout.cpp)
verifies the packed `UdpMsg` header, union members, input-bit offset, and packet
sizes for empty and nine-bit input payloads. This catches compiler-packing or
field changes before they silently alter peer-visible datagrams.

It does not prove safe parsing, delivery, endianness across different hosts, or
protocol-version compatibility; those require separate execution tests.

### Windows with MinGW-w64

#### MinGW: registered tests

Runs every [shared test](#shared-tests) with the `windows_` prefix, except
the three headless Vector War tests (`vectorwar_headless_loopback`,
`vectorwar_matchmaking_loopback`, `vectorwar_headless_negative_contracts`):
MinGW builds neither Vector War's Win32/GDI
frontend nor its headless app. Exports and runtime imports are checked in the
[CI lane](#mingw-ci-lanes).

`windows_peer_loopback_default_timer` (see [MSVC](#msvc-registered-tests))
also runs here.

#### MinGW: run locally

From an MSYS2 `MINGW64` (or `MINGW32`) shell:

```bash
cmake -S . -B build/mingw -G Ninja -DCMAKE_BUILD_TYPE=Release
cmake --build build/mingw --parallel
ctest --test-dir build/mingw --output-on-failure
```

#### MinGW: CI lanes

[`mingw-compatibility.yml`](../../.github/workflows/mingw-compatibility.yml)
runs x64 (`MINGW64`) and x86 (`MINGW32`), both MSVCRT and both libraries: full
CTest, installed consumers for every linkage, the export manifest, and a check
that `libGGPO.dll` imports no MinGW runtime DLLs.

#### MinGW: toolchain isolation

A separate job on one runner with both toolchains proves that MSVC and MinGW
SDKs reject each other's CMake consumers, and that a MinGW program runs against
the MSVC `GGPO.dll`.

### Linux

#### Linux: registered tests

Runs every [shared test](#shared-tests) with the `linux_` prefix, plus the
tests below. The layout tests reuse the frozen Windows sources, whose values
are identical on LP64; see the
[Linux baseline README](../../tests/baseline/linux/README.md).

| Test | Code | What it tests |
| --- | --- | --- |
| `linux_exports` | [`check_exports.py`](../../tests/baseline/linux/check_exports.py), [`exports.txt`](../../tests/baseline/linux/exports.txt) | The shared library exports exactly the frozen `ggpo_*` symbols (shared builds) and no C++-mangled global `ggpo_*` function (since 1.1.0) |
| `linux_vectorwar_gui_host_contract` | [`sdl_host_contract_test.cpp`](../../tests/vectorwar/sdl_host_contract_test.cpp) | SDL2 frontend with `SDL_VIDEODRIVER=dummy`: bounds, input, renderer, the start screen driven with synthetic input, and the legend swatch color read back |
| `linux_vectorwar_frontend_smoke` | `VectorWar --frontend-smoke` | The SDL app opens and closes its window and renderer (`SDL_VIDEODRIVER=dummy`) |

#### Linux: run locally

Use the same Ubuntu 24.04 image as CI:

```bash
python3 scripts/linux/build_in_container.py --compiler gcc --out build/linux-gcc
python3 scripts/linux/build_in_container.py --compiler clang --library static \
  --sanitizers --out build/linux-sanitizers
```

#### Linux: CI lanes

[`linux-compatibility.yml`](../../.github/workflows/linux-compatibility.yml)
builds [`docker/linux/Dockerfile`](../../docker/linux/Dockerfile), then runs the
GCC and Clang lanes inside that image, each building both libraries. Each lane runs CTest,
installs the SDK, builds and executes external C11/C++98 consumers, and audits
the installed Linux library. Since 1.1.0 the audit
([`audit_linux_sdk.py`](../../scripts/ci/audit_linux_sdk.py)) also fails when
the library exports anything but `ggpo_*` functions or is built for another
architecture than the host's. The GCC lane's packages put the RPM's library in
`/usr/lib64`, and the lane installs that RPM with `dnf` in a `fedora:42`
container, where `ldconfig` must find `libGGPO.so.1` in `/usr/lib64` (1.0.0's
`/usr/lib` copy is not on that loader's path).

Those lanes build the library without Vector War, so each lane then configures
a second tree with `GGPO_BUILD_VECTORWAR=ON` (SDL2 from the image) and runs
the tests only that tree registers (`VECTORWAR_TREE_TESTS` in
[`build_in_container.py`](../../scripts/linux/build_in_container.py)): the
GUI host, legend and start-form contracts, `linux_vectorwar_frontend_smoke`,
and, since 1.1.0, the headless `vectorwar_headless_loopback`,
`vectorwar_matchmaking_loopback` and `vectorwar_headless_negative_contracts`,
which the Linux lanes did not run before.

[`sanitizer-qualification.yml`](../../.github/workflows/sanitizer-qualification.yml)
runs manually and weekly. It uses the same image to instrument production GGPO,
the registered tests of the SDK tree, and installed static-library consumers
with Clang ASan and UBSan. The Vector War tree tests (headless and matchmaking
loopback, GUI host, frontend smoke) are not built with sanitizers
([`build_in_container.py`](../../scripts/linux/build_in_container.py) skips
that tree under `--sanitizers`).
Sanitizer findings fail immediately and the workflow retains CTest evidence.
On Linux the script sets `ASAN_OPTIONS=detect_leaks=1:halt_on_error=1` and
`UBSAN_OPTIONS=halt_on_error=1:print_stacktrace=1`; the Windows MSVC job sets
`ASAN_OPTIONS=halt_on_error=1:detect_stack_use_after_return=1`. Since 1.1.0 the
Android job sets `ASAN_OPTIONS=halt_on_error=1` and the Linux `UBSAN_OPTIONS`,
and [`run_on_device.py`](../../tests/android/run_on_device.py) forwards both to
the device, so an Android UBSan finding fails its test too. It leaves out
`detect_leaks`: LLVM builds no LeakSanitizer into Android runtimes for API
levels below 28, and `detect_leaks=1` there aborts every process at startup.
A sanitizer build
configured by hand needs the same variables: without them UBSan prints its
finding and carries on, the test still passes, and CTest hides the output.
A test that passes on a `PASS_REGULAR_EXPRESSION` ignores its exit status, so
each such test also sets a `FAIL_REGULAR_EXPRESSION` for sanitizer reports
(`GGPO_SANITIZER_FAIL_REGEX` in [`tests/CMakeLists.txt`](../../tests/CMakeLists.txt));
a report printed after the pass line still fails it.

### macOS

The library is built for macOS 11 and later and tested on macOS 15 and 26, the
only versions GitHub-hosted runners offer:

| Dimension | Covered by | Meaning |
| --- | --- | --- |
| Architecture | One universal build (arm64 + x86_64) | Both slices ship in every binary and both run in CI |
| Tested runtime | `macos-15`, `macos-26` (Apple Silicon); `macos-15-intel`, `macos-26-intel` | The same binaries run natively on each; no Rosetta |
| macOS 11–14 | Build-time checks only | `-Werror=unguarded-availability-new` and the `minos 11.0` audit; behaviour on 11–14 is not run |
| Toolchain | Xcode 16.4, pinned in the workflow | Bumped deliberately; a newer Xcode that drops the 11.0 target fails the build |

Apple Clang contracts `a*b+c` into fused multiply-add on arm64, so Apple builds
use `-ffp-contract=off` like Android.

#### macOS: registered tests

Runs every [shared test](#shared-tests) with the `macos_` prefix, plus:

| Test | Code | What it tests |
| --- | --- | --- |
| `macos_exports` | [`check_exports.py`](../../tests/baseline/linux/check_exports.py), [`exports.txt`](../../tests/baseline/linux/exports.txt) | `libGGPO.dylib` exports exactly the frozen `ggpo_*` symbols (Mach-O names without the leading underscore) and no C++-mangled global `ggpo_*` function (since 1.1.0) |
| `macos_vectorwar_gui_host_contract` | [`sdl_host_contract_test.cpp`](../../tests/vectorwar/sdl_host_contract_test.cpp) | The app's SDL2 frontend on the dummy driver: bounds, renderer, input, clock, start screen and legend |
| `macos_vectorwar_frontend_smoke` | `VectorWar.app --frontend-smoke` | The real app bundle opens and closes its SDL window and renderer |

SDL2 is the pinned 2.30.9 source built by
[`build_sdl2.sh`](../../scripts/macos/build_sdl2.sh) as a static universal
macOS 11 library (cached in CI), the same build the release app links.

#### macOS: run locally

```bash
cmake -S . -B build/macos -DCMAKE_BUILD_TYPE=Release \
  -DCMAKE_OSX_ARCHITECTURES="arm64;x86_64" -DGGPO_BUILD_VECTORWAR_GUI=OFF
cmake --build build/macos --parallel
cmake --install build/macos --prefix build/macos/install
python3 scripts/macos/audit_binaries.py build/macos/install \
  --arch arm64 --arch x86_64 --minos 11.0
```

The deployment target defaults to 11.0. With `GGPO_RUN_TESTS_ON_BUILD` on (the
default), the build runs CTest.

#### macOS: CI lanes

[`macos-compatibility.yml`](../../.github/workflows/macos-compatibility.yml)
builds once on `macos-15`, installs the SDK, and runs
[`audit_binaries.py`](../../scripts/macos/audit_binaries.py): every installed
Mach-O file must carry both slices, and every object in each slice must record
minimum macOS 11.0. The build tree is packed and every test runner unpacks it
at the same path and runs CTest, three tests at a time, on those exact
binaries. The four test runners start together after the build, so the
workflow holds at most four of the account's five macOS jobs at once.

The build job also builds and runs the C11 and C++98
[installed-SDK consumers](../../tests/consumer/verify_consumers.py) as
universal binaries for the default, static and shared linkages; `otool -L`
proves each one's dependency on `libGGPO.dylib` (or its absence). The release
workflow's `package-macos` job repeats them against the extracted archive.

The release workflow's `package-vectorwar-macos` job builds the unsigned
`.dmg`, mounts it, and checks the app as a player gets it: both slices,
minimum macOS 11.0 in the binary and in `LSMinimumSystemVersion`, the app
icon (`VectorWar.icns`), no external
SDL2 or GGPO library, and `--frontend-smoke` from inside the mounted image.

### Android

The Android contract separates CPU ABI, device API level, and NDK revision:

| Axis | CI coverage | Contract |
| --- | --- | --- |
| ABI | `arm64-v8a`, `armeabi-v7a`, `x86_64` | Release libraries, installed consumers, exports, dependencies, ABI ceiling, and shared tests |
| API level | API 21 and API 35 x86_64 emulators | API 21 remains the supported floor; API 35 represents a current Android runtime |
| Native execution | 64-bit ARM, 32-bit ARM, and x86_64 runners | Static test fixtures execute for every packaged ABI without substituting a cross-compile-only result; armeabi-v7a falls back to qemu-user on arm64 machines without 32-bit ARM support |
| APK | One APK containing all three ABIs | Launcher, SDL frontend, native library loading, and frontend-ready marker on API 21 and API 35 |
| NDK revision | Release SDK: pinned r27 LTS (`release-packages.yml`); other lanes: runner-provided `ANDROID_NDK_LATEST_HOME` | The release records the revision in `TOOLCHAIN.txt` and builds installed consumers for every ABI with it; other lanes print the exact revision into CI evidence; NDKs older than r27 are not promised |

An “older Android” result refers to the API 21 runtime and imported-symbol
ceiling, not to compiling with an older NDK. The public multi-platform game
uses an `x86_64` headless peer, linked dynamically against bionic, on an
API 35 emulator; the broader Android workflow qualifies the packaged ABIs.

#### Android: registered tests

Runs every [shared test](#shared-tests) with the `android_` prefix, plus the
tests below. [`run_on_device.py`](../../tests/android/run_on_device.py) is
CMake's cross-compiling emulator: it pushes executables and shared libraries
through `adb`, runs them on API 21 and a current emulator, and returns their
output and exit status to CTest. Static arm64-v8a, armeabi-v7a, and x86_64
fixtures also run natively on matching Linux runners. The GUI host test is
registered when SDL2 is supplied (`GGPO_ANDROID_SDL2_SOURCE_DIR`), as in the
emulator CI job; the [APK smoke](#android-sdk-audit-and-apk-smoke) covers the
packaged app.

| Test | Code | What it tests |
| --- | --- | --- |
| `android_exports` | [`check_exports.py`](../../tests/baseline/linux/check_exports.py), [`exports.txt`](../../tests/baseline/linux/exports.txt) | The shared library exports exactly the frozen `ggpo_*` symbols (shared builds) and no C++-mangled global `ggpo_*` function (since 1.1.0) |
| `android_vectorwar_gui_host_contract` | [`sdl_host_contract_test.cpp`](../../tests/vectorwar/sdl_host_contract_test.cpp) | The APK's SDL2 frontend on the dummy driver: bounds, renderer, input, clock, start screen and legend |

#### Android: run locally

With an emulator or device visible to `adb` (`ANDROID_SERIAL` selects one):

```bash
cmake -S . -B build/emu -G Ninja \
  -DCMAKE_TOOLCHAIN_FILE="$ANDROID_NDK_HOME/build/cmake/android.toolchain.cmake" \
  -DANDROID_ABI=x86_64 -DANDROID_PLATFORM=21 -DCMAKE_BUILD_TYPE=Release \
  -DBUILD_TESTING=ON \
  "-DCMAKE_CROSSCOMPILING_EMULATOR=python3;$PWD/tests/android/run_on_device.py"
cmake --build build/emu --parallel
ctest --test-dir build/emu --output-on-failure --timeout 300
```

#### Android: CI lanes

[`android-compatibility.yml`](../../.github/workflows/android-compatibility.yml)
builds all three ABIs, runs static fixtures natively on matching Linux runners,
and runs the full suite on API 21 and API 35 x86_64 emulators. ASan+UBSan on an
x86_64 emulator runs weekly in
[`sanitizer-qualification.yml`](../../.github/workflows/sanitizer-qualification.yml).

armeabi-v7a runs on the `ubuntu-24.04-arm` label, but not every machine behind
it executes 32-bit ARM: on those, every test fails at launch with "Exec format
error". [`arm32_exec.sh`](../../.github/ci/arm32_exec.sh) first starts one test
binary. If the kernel refuses it, the script installs `qemu-user-static` and
registers `qemu-arm` with `binfmt_misc`, so CTest and the Python harnesses run
the same binaries under emulation unchanged. The job logs `mode=native` or
`mode=qemu`, with an "armeabi-v7a under qemu" notice for the latter.

On some of those machines qemu cannot help: qemu-arm passes bionic's startup
`personality(PER_LINUX32)` call to a kernel without AArch32, which rejects it,
so every binary aborts ("error setting PER_LINUX32 personality"). The probe
therefore must not crash under qemu either; if it does, the probe step fails
with that output instead of reporting `mode=qemu`, and a re-run (on another
machine) is the remedy. Runs 50582817838, 50585498762, 50588801900 and
50638656722 hit this before the check existed.

```mermaid
flowchart LR
    Probe["Start one<br/>armeabi-v7a binary"] --> Q{"Exec format<br/>error?"}
    Q -->|no| Native(["mode=native:<br/>CTest as before"])
    Q -->|yes| Qemu["Install qemu-user-static,<br/>register qemu-arm"] --> Again{"Starts now?"}
    Again -->|yes| Crash{"Crashes?"}
    Crash -->|no| Emu(["mode=qemu:<br/>CTest unchanged"])
    Crash -->|"yes (no AArch32)"| Fail
    Again -->|no| Fail(["Fail: re-run"])
```

The APK job also compiles the launcher's
[`StartArgs.java`](../../src/apps/vectorwar/android/app/src/main/java/org/ggponext/vectorwar/StartArgs.java)
with [`StartArgsTest.java`](../../tests/android/StartArgsTest.java) using plain
`javac` and runs it on the JVM, so the Android form builds the same arguments
as the C++ start-form model.

#### Android: SDK audit and APK smoke

The Android SDK lane separately verifies all three installed prefixes:

- frozen public layout and 16-symbol export manifest;
- API 21 imported-symbol ceiling and system-only dependencies;
- 16 KB load alignment on 64-bit ABIs;
- C11/C++98 public-header compilation and installed consumers; and
- rejection when a host Linux project consumes an Android SDK or vice versa.

The Vector War APK smoke installs and launches the SDL frontend on API 21 and
API 35, then waits for the application's explicit frontend-ready log marker.

## Common to all platforms

### Shared tests

Every platform runs these tests from the same source. The platform sections
list only what a platform adds or skips. GGPO and every test compile as
gnu++98 (`CMAKE_CXX_STANDARD 98` in
[`properties.cmake`](../../src/cmake/properties.cmake)), so tests cannot use
C++11 features such as `alignas`.

**Platform-prefixed:** one copy per platform, named `windows_`, `linux_`, `macos_` or
`android_` (MinGW uses `windows_`). The `static_` rows need a build with both
libraries, which is the default.

| Test | Code | What it tests |
| --- | --- | --- |
| `<platform>_public_layout` | [`public_layout.cpp`](../../tests/baseline/windows/public_layout.cpp) | Public struct sizes, offsets, enum values and callback order match the frozen ABI |
| `<platform>_packet_layout` | [`packet_layout.cpp`](../../tests/baseline/windows/packet_layout.cpp) | Packed `UdpMsg` wire layout and packet sizes are byte-identical |
| `<platform>_synctest_smoke` | [`synctest_smoke.cpp`](../../tests/smoke/synctest_smoke.cpp) | Local rollback: save, load and replay converge to the reference state |
| `confirmed_input_contract` | [confirmed_input.cpp](../../tests/smoke/confirmed_input.cpp) | Two real loopback sessions, forced rollback, exact confirmed inputs, simulated late readers and recovery |
| `confirmed_input_limits` | [confirmed_input_limits_test.cpp](../../tests/unit/confirmed_input_limits_test.cpp) | Unreleased PR #67 on 1.1.0: 1–18 byte input boundaries, up to 4 players, fixed delays 0/3, full composite bytes and ordered future confirmation |
| `<platform>_peer_loopback` | [`run_peer_smoke.py`](../../tests/smoke/run_peer_smoke.py), [`peer_smoke.cpp`](../../tests/smoke/peer_smoke.cpp) | Two processes play 180 frames over real UDP and finish with equal checksums |
| `<platform>_peer_schema2_loopback` | [`run_schema2_loopback.py`](../../tests/e2e/run_schema2_loopback.py) | The cross-platform result schema and completion barrier, run locally |
| `<platform>_peer_negative_contracts` | [`peer_runner_negative.py`](../../tests/smoke/peer_runner_negative.py) | The peer runner rejects startup failure, timeout, divergence and dirty shutdown |
| `<platform>_embedder_close-notice` | [`embedder_contracts.py`](../../tests/smoke/embedder_contracts.py), [`peer_smoke.cpp`](../../tests/smoke/peer_smoke.cpp) | One peer closes its session; how soon the other one reports the disconnect ([embedder contracts](#embedder-contracts)) |
| `<platform>_embedder_delay-increase` | [`embedder_contracts.py`](../../tests/smoke/embedder_contracts.py), [`peer_smoke.cpp`](../../tests/smoke/peer_smoke.cpp) | One peer raises its frame delay mid-session; both must finish with equal checksums |
| `<platform>_embedder_max-delay-raise` | [`embedder_contracts.py`](../../tests/smoke/embedder_contracts.py), [`peer_smoke.cpp`](../../tests/smoke/peer_smoke.cpp) (app peer build) | Audit pass 4: with the ceiling at `GGPO_MAX_FRAME_DELAY`, one peer raises its delay from 0 to 60 mid-session; both must finish with equal checksums |
| `<platform>_embedder_synctest-mismatch` | [`embedder_contracts.py`](../../tests/smoke/embedder_contracts.py), [`synctest_mismatch.cpp`](../../tests/smoke/synctest_mismatch.cpp) | A forced SyncTest checksum mismatch: reported, the session runs on, and what it writes to `synclogs/` |
| `<platform>_embedder_app-messages` | [`embedder_contracts.py`](../../tests/smoke/embedder_contracts.py), [`peer_smoke.cpp`](../../tests/smoke/peer_smoke.cpp) | Two peers exchange application messages: each arrives from the right player with the right content, the checksum equals a run without messages, and nothing gets through when one side leaves them off |
| `<platform>_embedder_no-input-disconnect` | [`embedder_contracts.py`](../../tests/smoke/embedder_contracts.py), [`peer_smoke.cpp`](../../tests/smoke/peer_smoke.cpp) | A peer leaves after the handshake, before its first input (timeout, goodbye, `ggpo_disconnect_player`); the other reports one disconnect, plays on alone and matches a reference with that player disconnected from frame 0 (#43) |
| `<platform>_synctest_logging_opt_in` | [`synctest_mismatch.cpp`](../../tests/smoke/synctest_mismatch.cpp) | With `ggpo_set_synctest_logging` on (`GGPO_SMOKE_SYNCTEST_LOGS=1`), SyncTest still writes its `synclogs/` files |
| `<platform>_synctest_log_lines` | [`synctest_log.cpp`](../../tests/smoke/synctest_log.cpp) | Since 1.1.0: with logging on, a `ggpo_log` line written during frame 5 is in `synclogs/log-0005-original.log`; the first mismatch message names the frame in `first_mismatch_frame`; no mismatched frame is printed as matching (`FAIL_REGULAR_EXPRESSION`) |
| `<platform>_spectator_host_close`, `<platform>_spectator_host_silent` | [`spectator_smoke.cpp`](../../tests/smoke/spectator_smoke.cpp) | Since 1.1.0, in one process over loopback: a spectator follows a host for 60 frames, then reports `GGPO_EVENTCODE_DISCONNECTED_FROM_PEER` within 1 s of the host closing (the goodbye), or after the 5 s timeout, not before 4 s, when the host goes silent. Its two ports come from the test's base and the process id, so concurrent runs don't share them |
| `<platform>_native_receive_contract` | [`native_receive_test.cpp`](../../tests/platform/native_receive_test.cpp) | A send to a closed port does not fail the next receive on the native adapter |
| `<platform>_native_assert_suppressed` | [`assertion_process.py`](../../tests/contract/assertion_process.py), [`native_assert_test.cpp`](../../tests/platform/native_assert_test.cpp) | A failed `ASSERT` on the native adapter with a handler that takes over: exit status 1; the stderr line on POSIX, none on Windows |
| `<platform>_native_assert_default` | [`assertion_process.py`](../../tests/contract/assertion_process.py), [`native_assert_test.cpp`](../../tests/platform/native_assert_test.cpp) | POSIX only (on Windows it would open the message box): no handler, the stderr line, exit status 1 |
| `<platform>_native_assert_debugger_wait` | [`assertion_process.py`](../../tests/contract/assertion_process.py), [`native_assert_test.cpp`](../../tests/platform/native_assert_test.cpp) | POSIX only: with `ggpo.debugger.wait=1` the process stops itself (`SIGSTOP`) after the stderr line even though the handler took over, and exits with status 1 after `SIGCONT`. Skipped under the Android device launcher |
| `<platform>_synctest_mismatch_trace` | [`assertion_process.py`](../../tests/contract/assertion_process.py), [`synctest_mismatch.cpp`](../../tests/smoke/synctest_mismatch.cpp) | Mismatches with a handler that takes over: the stderr line on POSIX, none on Windows; the run completes with status 0 |
| `<platform>_static_synctest_smoke` | [`synctest_smoke.cpp`](../../tests/smoke/synctest_smoke.cpp) | SyncTest again, linked to the static library |
| `<platform>_static_peer_loopback` | [`run_peer_smoke.py`](../../tests/smoke/run_peer_smoke.py) | Peer loopback again, linked to the static library |
| `<platform>_platform_conformance` | [`platform_conformance_test.cpp`](../../tests/platform/conformance/platform_conformance_test.cpp) | The native OS adapter: clock, waits, config, endpoints, UDP lifecycle |
| `<platform>_vectorwar_native_host_contract` | [`native_host_contract_test.cpp`](../../tests/vectorwar/native_host_contract_test.cpp) | Vector War native clock, sleep, bounds, input and diagnostics |

**Unprefixed:** the same name on every platform.

| Test | Code | What it tests |
| --- | --- | --- |
| `embedder_contract_harness` | [`test_embedder_contracts.py`](../../tests/smoke/test_embedder_contracts.py) | The [embedder contracts](#embedder-contracts) harness prints each run's output and results whenever an outcome differs from the expected one, and only then (peers stubbed) |
| `cross_host_result_contract` | [`test_result_schema.py`](../../tests/e2e/test_result_schema.py) | E2E result schema and the independent state oracle |
| `cross_host_orchestration_contract` | [`test_orchestration.py`](../../tests/e2e/test_orchestration.py) | E2E matrix completeness and control-request authentication |
| `cross_host_rendezvous_contract` | [`test_rendezvous.py`](../../tests/e2e/test_rendezvous.py) | E2E rendezvous record fails closed on stale or duplicate data; discovery backs off, and a rate-limited request waits for the reset within a bounded budget |
| `cross_host_rendezvous_cleanup_contract` | [`test_rendezvous_cleanup.py`](../../tests/e2e/test_rendezvous_cleanup.py) | The end-of-run cleanup removes exactly this run's rendezvous deployments |
| `ci_area_rules_contract` | [`.github/ci/tests`](../../.github/ci/tests) | Repository rules: which workflows a changed path runs ([`test_affected_areas.py`](../../.github/ci/tests/test_affected_areas.py)), the E2E matrix order, the partner waits and the one Intel role in each macOS–macOS pair ([`test_e2e_matrix.py`](../../.github/ci/tests/test_e2e_matrix.py)), which macOS failures a missing runner excuses, in the checks and in a release ([`test_runner_availability.py`](../../.github/ci/tests/test_runner_availability.py)), the armeabi-v7a qemu fallback ([`test_arm32_exec.py`](../../.github/ci/tests/test_arm32_exec.py)), the manual macOS network diagnostics ([`test_macos_network_diagnostics.py`](../../.github/ci/tests/test_macos_network_diagnostics.py)), when a `master` push skips a workflow its pull request already ran on the same tree ([`test_tested_merge.py`](../../.github/ci/tests/test_tested_merge.py)), which pull requests in a stack get full CI ([`test_stack_scope.py`](../../.github/ci/tests/test_stack_scope.py)), the release packaging pins (Ubuntu 22.04 image, glibc 2.35 ceiling, NDK r27) and a tag publishing without excused macOS packages ([`test_release_packaging.py`](../../.github/ci/tests/test_release_packaging.py)), CTest labels on every fixed-name and platform-prefixed test ([`test_test_labels.py`](../../.github/ci/tests/test_test_labels.py)), the Infrastructure push filter covering the public game's build ([`test_infrastructure_paths.py`](../../.github/ci/tests/test_infrastructure_paths.py)), every SDL2 download checking the pinned checksum ([`test_sdl2_pin.py`](../../.github/ci/tests/test_sdl2_pin.py)), the Android sanitizer options and their forwarding to the device ([`test_android_sanitizer_options.py`](../../.github/ci/tests/test_android_sanitizer_options.py)), status functions only in `if:` in every workflow ([`test_workflow_expressions.py`](../../.github/ci/tests/test_workflow_expressions.py)), the rendezvous cleanup running on cancellation without failing its job ([`test_rendezvous_cleanup_steps.py`](../../.github/ci/tests/test_rendezvous_cleanup_steps.py)), the platform peer timeouts for the schema 2 loopback ([`test_peer_timeouts.py`](../../.github/ci/tests/test_peer_timeouts.py)), the client, server and deployed matchmaking port agreeing ([`test_matchmaking_port.py`](../../.github/ci/tests/test_matchmaking_port.py)), a time limit on every macOS job ([`test_macos_timeouts.py`](../../.github/ci/tests/test_macos_timeouts.py)), the DEB's `libc6` minimum against the library and the ceiling ([`test_deb_glibc.py`](../../.github/ci/tests/test_deb_glibc.py)), the E2E manifest count and the guides' Android and RPM install paths against the code ([`test_doc_facts.py`](../../.github/ci/tests/test_doc_facts.py)), every required workflow running on every pull request and not on edits ([`test_gate_triggers.py`](../../.github/ci/tests/test_gate_triggers.py)), the release version in the guides' file names, the release notes' first section and its upgrade links, and the Linux baseline's export count ([`test_release_version.py`](../../.github/ci/tests/test_release_version.py)), both macOS aggregates waiving a run cancelled by hand ([`test_run_cancelled_flag.py`](../../.github/ci/tests/test_run_cancelled_flag.py)), the public game's Android library check and the Linux lanes running the suite once ([`test_ci_checks_fail.py`](../../.github/ci/tests/test_ci_checks_fail.py)), and the planning-trio structure and [`AGENTS.md`](../../AGENTS.md) ([`test_planning_trios.py`](../../.github/ci/tests/test_planning_trios.py)). Also run on every PR, without a build, by [Repository rules](CIWorkflows.md#repository-rules) |
| `public_multiplatform_game_contract` | [`test_public_multiplatform_game.py`](../../tests/e2e/test_public_multiplatform_game.py) | Public multi-platform game harness: server parsing, peer command line, and the validator that decides whether the live match converged |
| `fake_platform_synctest` | [`synctest_smoke.cpp`](../../tests/smoke/synctest_smoke.cpp), [`platform_fake.cpp`](../../tests/platform/fake/platform_fake.cpp) | Production rollback core runs with no OS adapter at all |
| `fake_platform_contract` | [`platform_fake_test.cpp`](../../tests/platform/fake/platform_fake_test.cpp) | The deterministic fake adapter itself: virtual time, fallbacks, failures |
| `input_queue_contract` | [`input_queue_test.cpp`](../../tests/unit/input_queue_test.cpp) | Input prediction, confirmation and frame delay, including padding frames when the delay goes up mid-session |
| `sync_contract` | [`sync_contract_test.cpp`](../../tests/unit/sync_contract_test.cpp) | Rollback bookkeeping: save, load and replay windows; a rollback to frame 0 after a start on prediction alone, as when a player is disconnected before any input (#43) |
| `timesync_contract` | [`timesync_test.cpp`](../../tests/unit/timesync_test.cpp) | Frame-advantage estimation and recommended waits |
| `core_utilities_contract` | [`core_utilities_test.cpp`](../../tests/unit/core_utilities_test.cpp) | Ring buffer, static buffer and bit-vector encoding |
| `protocol_contract` | [`protocol_test.cpp`](../../tests/unit/protocol_test.cpp) | Packet validation: exact sizes, truncated, trailing or unknown messages; a new message starts zeroed, so unused fields carry no heap bytes (since 1.1.0) |
| `diagnostics_contract` | [`diagnostics_contract_test.cpp`](../../tests/contract/diagnostics_contract_test.cpp) | Send and receive failures reach the diagnostic handler, rate-limited per kind |
| `diagnostics_assert_suppressed_contract` | [`diagnostics_contract_test.cpp`](../../tests/contract/diagnostics_contract_test.cpp) | An assertion calls the handler once; a non-zero return skips the default UI |
| `diagnostics_assert_default_contract` | [`diagnostics_contract_test.cpp`](../../tests/contract/diagnostics_contract_test.cpp) | An assertion calls the handler once; a zero return keeps the default UI |
| `diagnostics_assert_suppressed_exit`, `diagnostics_assert_default_exit` | [`assertion_process.py`](../../tests/contract/assertion_process.py), [`diagnostics_contract_test.cpp`](../../tests/contract/diagnostics_contract_test.cpp) | The same two cases: the platform reports the assertion once either way, and the process exits with status 1 |
| `goodbye_contract` | [`goodbye_test.cpp`](../../tests/unit/goodbye_test.cpp) | Closing a running endpoint sends exactly three `Input` messages with `disconnect_requested` set, each with its own sequence number, then nothing |
| `app_message_contract` | [`app_message_test.cpp`](../../tests/unit/app_message_test.cpp) | The type-8 bytes on the wire, rejection of malformed packets, per-player enabling and the 16-message queue |
| `app_message_api_contract` | [`app_message_api_test.cpp`](../../tests/contract/app_message_api_test.cpp) | Every error code the application-message API documents; since 1.1.0 a remote player who left stays `NOT_SYNCHRONIZED`, also after the shutdown timer |
| `robustness_contract` | [`robustness_test.cpp`](../../tests/unit/robustness_test.cpp) | Since 1.1.0: `Input` packets with a bad input size, a bit past the input size, a stream cut inside an entry or a frame past the next one are dropped whole, while a connected status that goes backwards keeps the packet's input; a peer that stops acknowledging is disconnected once instead of filling the unacknowledged history; the disconnect timeout across the 32-bit clock wrap; no interrupted event when the notice is due at the timeout. Audit pass 3 adds: a disconnected player's lowered last frame is kept (`status`); a first frame above `GGPO_MAX_FRAME_DELAY` or at 0xFFFFFFFF is dropped (`first-frame`); input of another size than the backend's is dropped (`size`); input before the endpoint synchronizes is dropped and taken once resent (`syncing`); 70 new frames in one packet are queued in two parts (`flood`); noisy 18-byte frames are split over packets that stay under `MAX_COMPRESSED_BITS` and decode (`sender`). Audit pass 4 adds: a goodbye while synchronizing disconnects the endpoint once (`goodbye-syncing`), and a second, lower disconnect report for one player re-simulates without a second `DISCONNECTED_FROM_PEER` (`disconnect-once`). Audit pass 5 adds: a goodbye while synchronizing with the peer's real magic number, learned from its `SyncReply`, and one with another magic still rejected (`goodbye-magic`); a disconnect handled in the same poll as a misprediction at an earlier frame re-simulates from that frame, with no assertion and the peer's real inputs replayed (`disconnect-rollback`); local input for a remote player's handle refused (`local-input-handle`); and, for spectator frames a peer never sent, the input the host's game ran with instead of uninitialized bytes: the peer's last input, or zeros if it sent none (`spectator-gap`; pass 5 sent zeros, corrected in pass 6). A section name (`input`, `queue`, `wrap`, `notify`, `status`, `first-frame`, `size`, `syncing`, `flood`, `sender`, `goodbye-syncing`, `disconnect-once`, `goodbye-magic`, `disconnect-rollback`, `local-input-handle`, `spectator-gap`) runs one case; an unknown name fails |
| `udp_receive_contract` | [`udp_receive_test.cpp`](../../tests/unit/udp_receive_test.cpp) | A failed receive skips one datagram and the loop keeps reading, bounded per poll |
| `udp_send_contract` | [`udp_send_test.cpp`](../../tests/unit/udp_send_test.cpp) | A failed UDP send (would block or error) is logged and dropped, never an assertion |
| `public_api_contract` | [`public_api_contract_test.cpp`](../../tests/contract/public_api_contract_test.cpp) | All 16 original public entry points: construction, lifecycle, null guards, config, logging; since 1.1.0 the input-size limits (18 bytes per player in P2P, `input_size × num_players` for SyncTest, spectating and spectators), the `num_players` and SyncTest `frames` ranges, null and wrong-size input buffers, a negative frame delay, a SyncTest whose saves fail on frames it never loads, and a frame counted once when it mismatches twice; the frame delay limits, `ggpo_set_max_frame_delay` and a remote handle (`frame-delay`), `GGPO_MAX_SPECTATORS` spectators and a rejected 33rd (`spectators`), a NULL SyncTest input (`synctest-null`), and a frame delay refused for a slot not added yet, which then does not hold a lower maximum up (`delay-handle`, audit pass 4). A section name (`limits`, `inputs`, `failed-save`, `count-frames`, `frame-delay`, `spectators`, `synctest-null`, `delay-handle`) runs one of the 1.1.0 cases; an unknown name fails |
| `default_build_type_contract` | [`default_build_type.py`](../../tests/contract/default_build_type.py) | Since 1.1.0 a single-config configure without `CMAKE_BUILD_TYPE` is `Release`; multi-config generators keep none (native builds only) |
| `cmake_<section>_contract` | [`cmake_contract.py`](../../tests/contract/cmake_contract.py) | Since 1.1.0, one test per section (native builds only): `embed`, a parent project's `add_subdirectory` keeps its build type, configuration types, CPack name and tests, gets no GGPO install rules, and links `GGPO::GGPO`; `shared-libs`, setting, flipping and removing `BUILD_SHARED_LIBS` in one build directory resets the flavors, and an explicit `GGPO_BUILD_STATIC=OFF` stays; since audit pass 4, the reset also wins over a `GGPO_BUILD_SHARED` passed in the same configure, and a later configure changes it; `sdk-off` (not on MinGW, which has no Vector War), `GGPO_BUILD_SDK=OFF` builds the headless Vector War against an installed SDK; `check-deps`, `ggpo_check` depends on every program a registered test runs (from `--graphviz`, CMake 3.17+); `embed-mt` (MSVC only, audit pass 4), a parent with `CMAKE_MSVC_RUNTIME_LIBRARY` on the static runtime embeds static GGPO, whose projects use that runtime, and links; `python` (audit pass 4), a `PYTHON_EXECUTABLE` passed in is what CTest runs, so the macOS Intel test runners find their own Python; `test-tools` (since #98), the `GGPO_TEST_CMAKE`, `GGPO_TEST_C_COMPILER` and `GGPO_TEST_CXX_COMPILER` passed in are what the build contracts run, for the same runners; `embed-output` (audit pass 5), a Release parent with output directories of its own finds embedded shared GGPO in them; `embed-tests` (audit pass 6), a parent with none that turns on GGPO's tests gets the shared library and the test programs in one directory, in Release and (since the review of #93) RelWithDebInfo. Each failed on the CMake files before 1.1.0's build fixes |
| `fake_platform_conformance` | [`platform_conformance_test.cpp`](../../tests/platform/conformance/platform_conformance_test.cpp) | The shared adapter conformance contract against the fake adapter |
| `vectorwar_state_contract` | [`gamestate_contract_test.cpp`](../../tests/vectorwar/gamestate_contract_test.cpp) | Vector War simulation hits the canonical checkpoints over 180 frames |
| `vectorwar_gameplay_contract` | [`gameplay_determinism_test.cpp`](../../tests/vectorwar/gameplay_determinism_test.cpp) | Vector War starts and initialization are identical on every platform |
| `vectorwar_legend_contract` | [`legend_contract_test.cpp`](../../tests/vectorwar/legend_contract_test.cpp) | Legend rows (`P2 Android direct`), platform numbering shared with the wire protocol, player colors and the bitmap font |
| `vectorwar_start_form_contract` | [`start_form_contract_test.cpp`](../../tests/vectorwar/start_form_contract_test.cpp) | Start-screen fields become the same arguments as the command line, with one error message per bad field; the command lines' player (1-4) and spectator (up to 32) bounds; since audit pass 4, the shared command-line parser: ports 1 to 65535, `HOST:PORT`, `spectate` in any case, and spectating 3 or 4 players; since audit pass 5, the matchmade sync deadline (15 s without `RUNNING`, across the clock wrap) and its message |
| `vectorwar_path_proxy_contract` ² | [`path_proxy_contract_test.cpp`](../../tests/vectorwar/path_proxy_contract_test.cpp) | Audit pass 5: data from a LAN address two players advertise reaches GGPO from the loopback endpoint of the player validated there (loopback sockets, no server) |
| `vectorwar_ready_file_contract` | [`ready_file_contract_test.cpp`](../../tests/vectorwar/ready_file_contract_test.cpp) | Audit pass 4: the headless ready file (`vw_ready_file.h`) is written when settled, removed when not, retries a failed write or removal, and ends the run only after 2 s of failures |
| `vectorwar_headless_loopback` ¹ | [`run_headless_loopback.py`](../../tests/vectorwar/run_headless_loopback.py) | Two headless Vector War processes converge over UDP with rollback |
| `vectorwar_headless_negative_contracts` ¹ | [`headless_negative.py`](../../tests/vectorwar/headless_negative.py) | The Vector War runner rejects controlled failures, ports above 65535, and reports a ready file it cannot write |
| `matchmaking_server_contract` | [`services/matchmaking/tests`](../../services/matchmaking/tests) | Lobby and relay server: protocol v2/v3 and shared vectors, lobbies, `LEAVE`, relay forwarding, hole-punching candidates, expiry, rate limits per client and per IP, flood cost, real sockets on loopback; since audit pass 4, a limited `JOIN` keeps a player waiting, no empty groups, relay busy to the sender only, a `JOIN` after its `LEAVE` ignored, and `WAITING` counting fresh members |
| `vectorwar_matchmaking_server_start` | [`test_matchmaking_server.py`](../../tests/vectorwar/test_matchmaking_server.py), [`matchmaking_server.py`](../../tests/vectorwar/matchmaking_server.py) | The loopback tests start the real server on free contiguous ports and only once it listens; a taken relay port restarts it on new ports; a silent or exiting server fails with its output |
| `vectorwar_net_contract` | [`net_contract_test.cpp`](../../tests/vectorwar/net_contract_test.cpp), [`gen_net_vectors.py`](../../tests/vectorwar/gen_net_vectors.py) | Vector War's matchmaking codec against the server's shared vectors, SipHash, probe authentication, and the path selector on a fake clock |
| `vectorwar_net_proxy_loopback` ² | [`run_proxy_loopback.py`](../../tests/vectorwar/run_proxy_loopback.py), [`net_proxy_tool.cpp`](../../tests/vectorwar/net_proxy_tool.cpp) | Real server and one path proxy per player: 2 and 3 players switch to direct with data flowing; relay-only stays on the relay; an unreachable server and a user cancel end matchmaking with a clear error; against a scripted lobby, server full, rate limiting, relay busy (audit pass 4), a wrong group size and a cancel while binding, each sending `LEAVE`; a clock finer than 2 ms |
| `vectorwar_matchmaking_loopback` ¹ ² | [`run_matchmaking_loopback.py`](../../tests/vectorwar/run_matchmaking_loopback.py) | Real server and real Vector War sessions: 2, 3 and 4 players with every pair direct, a 3-player stall round (one player frozen with SIGSTOP for 1.5 s; every pair must recover to direct; POSIX only), 2 players relay-only; every group converges and two players reach the portable frozen checksum |

¹ Needs the headless Vector War app, which MinGW does not build.
² Native builds only (Linux, Windows MSVC, MinGW, macOS): a cross-compiled Android test
cannot reach the build host's loopback server.

### Coverage map

| Layer | Contract | Source | Runs against |
| --- | --- | --- | --- |
| Public ABI | Public sizes, offsets, enum values, callback order, and DLL/shared-object exports | [`public_layout.cpp`](../../tests/baseline/windows/public_layout.cpp), [`exports-x64.txt`](../../tests/baseline/windows/exports-x64.txt), [`linux/exports.txt`](../../tests/baseline/linux/exports.txt) | Compiled header, shared DLL and `libGGPO.so` |
| Installed consumers | C11 and C++98 programs build and run from installed files for every linkage: default, `GGPO_USE_STATIC=ON`, and `GGPO::shared`; each binary's real runtime dependency is checked. Since 1.1.0 a shared library (`plugin.c`) links GGPO too, which needs a position-independent `libGGPO.a`; the SDK may install into `lib` or `lib64` | [`tests/consumer`](../../tests/consumer/CMakeLists.txt), [`verify_consumers.py`](../../tests/consumer/verify_consumers.py) | Installed header plus shared and static libraries |
| Wire layout | Packed `UdpMsg` sizes, offsets, and representative packet lengths | [`packet_layout.cpp`](../../tests/baseline/windows/packet_layout.cpp) | Internal protocol structures on Windows, Linux, MinGW, Android and macOS |
| Portable core | Queue prediction, rollback/replay, time sync, containers, and bit encoding | [`tests/unit`](../../tests/unit/input_queue_test.cpp) | Production algorithms with deterministic state |
| Public API | Session construction, lifecycle, null guards, configuration, and logging | [`public_api_contract_test.cpp`](../../tests/contract/public_api_contract_test.cpp) | Production backends with fake services |
| Protocol safety | Exact packet sizes and truncated, trailing, or unknown messages | [`protocol_test.cpp`](../../tests/unit/protocol_test.cpp) | Production packet validator and receive guard |
| Platform contract | Virtual clock/wait, fallbacks, endpoint/socket results, failure, and cleanup | [`platform_fake_test.cpp`](../../tests/platform/fake/platform_fake_test.cpp) | Deterministic fake adapter |
| Native conformance | One clock/config/endpoint/UDP assertion source | [`platform_conformance_test.cpp`](../../tests/platform/conformance/platform_conformance_test.cpp) | Fake, Windows, Linux, Android and macOS adapters |
| Platform-free rollback | Production core linked without the Windows adapter | [`platform_fake.cpp`](../../tests/platform/fake/platform_fake.cpp), [`synctest_smoke.cpp`](../../tests/smoke/synctest_smoke.cpp) | Fake adapter and production rollback core |
| Sample simulation | Scripted Vector War inputs, explicit arena bounds, and canonical checkpoints | [`gamestate_contract_test.cpp`](../../tests/vectorwar/gamestate_contract_test.cpp), [`state_contract.cpp`](../../src/apps/vectorwar/state_contract.cpp) | Real sample `GameState` without a window or socket |
| Sample gameplay determinism | Exact cardinal starts and shared initialization semantics | [`gameplay_determinism_test.cpp`](../../tests/vectorwar/gameplay_determinism_test.cpp) | Same gameplay assertions on Windows, Linux, Android and macOS |
| Sample native hosts | Native clock, sleep, bounds, input and presentation ownership | [`native_host_contract_test.cpp`](../../tests/vectorwar/native_host_contract_test.cpp), [`win32_host_contract_test.cpp`](../../tests/vectorwar/win32_host_contract_test.cpp), [`sdl_host_contract_test.cpp`](../../tests/vectorwar/sdl_host_contract_test.cpp) | POSIX/Win32 adapter branches and the Windows, Linux, Android and macOS GUI hosts |
| Sample application loopback | Real Vector War callbacks, scripted host input, native UDP, rollback, and final golden state | [`headless_main.cpp`](../../src/apps/vectorwar/headless_main.cpp), [`run_headless_loopback.py`](../../tests/vectorwar/run_headless_loopback.py) | Two headless Vector War processes on Windows, Linux, Android or macOS |
| Sample application negatives | Startup, timeout, divergence, absent rollback, and dirty shutdown are rejected | [`headless_negative.py`](../../tests/vectorwar/headless_negative.py) | Fault-injected Vector War processes |
| Rollback behavior | Save, restore, synchronized input, replay, and deterministic final state | [`synctest_smoke.cpp`](../../tests/smoke/synctest_smoke.cpp) | SyncTest backend without sockets |
| Native transport | Handshake, events, prediction, rollback, UDP delivery, and shutdown | [`peer_smoke.cpp`](../../tests/smoke/peer_smoke.cpp), [`run_peer_smoke.py`](../../tests/smoke/run_peer_smoke.py) | Two native or on-device GGPO processes on every supported platform |
| Negative peer contracts | Startup, timeout, checksum mismatch, and shutdown failures are rejected | [`peer_runner_negative.py`](../../tests/smoke/peer_runner_negative.py) | Fault-injected real peer processes |
| Build compatibility | x64/Win32 Release and x64 Debug, each with both libraries | [`windows-compatibility.yml`](../../.github/workflows/windows-compatibility.yml) | Three Windows lanes |
| Linux transport | The same peer contract through POSIX UDP | [`peer_smoke.cpp`](../../tests/smoke/peer_smoke.cpp), [`platform_posix.cpp`](../../src/lib/ggpo/platform_posix.cpp) | Two native Linux processes |
| Linux package | GCC/Clang with both libraries, installed consumers and ABI ceiling | [`linux-compatibility.yml`](../../.github/workflows/linux-compatibility.yml) | Shared Ubuntu 24.04 image |
| MinGW-w64 | x64 (MINGW64) and x86 (MINGW32), both MSVCRT, with both libraries: full CTest, installed consumers, export manifest, no MinGW runtime imports | [`mingw-compatibility.yml`](../../.github/workflows/mingw-compatibility.yml) | MSYS2 on Windows runners |
| Toolchain isolation | MSVC and MinGW SDKs reject each other's CMake consumers; a MinGW program runs against the MSVC `GGPO.dll` | [`mingw-compatibility.yml`](../../.github/workflows/mingw-compatibility.yml) | One runner with both toolchains |
| Android compatibility | Three ABIs, API 21/current emulators, installed consumers, SDK audit and APK smoke; ASan + UBSan run in the weekly sanitizer workflow | [`android-compatibility.yml`](../../.github/workflows/android-compatibility.yml), [`tests/android`](../../tests/android) | NDK builds, native ARM execution, and x86_64 Android emulators |
| macOS compatibility | One universal build (macOS 11 minimum, both slices audited) tested on macOS 15 and 26, Apple Silicon and Intel; installed consumers; app frontend smoke | [`macos-compatibility.yml`](../../.github/workflows/macos-compatibility.yml), [`audit_binaries.py`](../../scripts/macos/audit_binaries.py) | Native macOS runners; SDL dummy display |
| Matchmaking server | Protocol, lobbies, relay, candidates, abuse limits | [`services/matchmaking/tests`](../../services/matchmaking/tests) | Python server, unit and real-socket loopback |
| Hole punching | Codec vs shared vectors, probe authentication, path selection, proxy forwarding, real sessions direct and relay-only | [`tests/vectorwar`](../../tests/vectorwar/net_contract_test.cpp), [`src/apps/vectorwar/net`](../../src/apps/vectorwar/net) | `VectorWarNet` on every platform; loopback sessions on native platforms |
| Start screen and legend | Fields map to the command-line arguments on every screen; dialog and SDL form driven by synthetic input; legend rows, platform numbering, colors (SDL swatch read back) and font | [`start_form_contract_test.cpp`](../../tests/vectorwar/start_form_contract_test.cpp), [`legend_contract_test.cpp`](../../tests/vectorwar/legend_contract_test.cpp), the GUI host contracts, [`StartArgsTest.java`](../../tests/android/StartArgsTest.java) | Portable tests everywhere; Win32 dialog on MSVC; SDL form on Linux and macOS (dummy driver) and the Android emulator; plain Java in the APK job |
| NAT traversal | Two-to-four-player mixed NAT converges; cone and LAN paths can go direct, restrictive paths retain relay fallback, impairment selects a measured viable route, direct loss falls back, and server loss does not stop an established direct match | [`nat-traversal.yml`](../../.github/workflows/nat-traversal.yml), [`run_nat_matrix.py`](../../tests/nat/run_nat_matrix.py) | Linux network namespaces with emulated NAT routers and `tc netem` on a hosted runner |
| Infrastructure | Terraform plan/state assertions, lint and server image on every relevant PR; trusted owner PRs add a real remote-state plan; matching `master` merges apply and verify DNS plus lobby health | [`infrastructure.yml`](../../.github/workflows/infrastructure.yml), [`deploy-matchmaking.yml`](../../.github/workflows/deploy-matchmaking.yml), [`infra/terraform`](../../infra/terraform/README.md) | Mocked providers for all PRs; repository secrets and the `matchmaking` approval boundary for real-cloud gates |
| Cross-host | Linux, Windows, MinGW, Android and macOS peers converge | [`cross-platform-e2e.yml`](../../.github/workflows/cross-platform-e2e.yml), [`tests/e2e`](../../tests/e2e) | Native hosted runners joined through ephemeral Tailscale nodes |
| Public multi-platform game | Every platform with a Vector War build completes one shared match with equal state through the deployed relay | [`public-multiplatform-game.yml`](../../.github/workflows/public-multiplatform-game.yml), [`public_multiplatform_game.py`](../../tests/e2e/public_multiplatform_game.py) | DuckDNS production name, OCI lobby/relay and one native hosted runner per supported game build |

### Shared contracts

The suite separates shared behavioral assertions from platform execution and
artifact inspection:

| Contract | Common test source | Platform-specific execution |
| --- | --- | --- |
| Core, API, protocol and rollback | One assertion set for algorithms, all 16 public entry points, packet validation and SyncTest | Compiled with each supported toolchain; fake services isolate shared behavior |
| Platform adapter | One [`platform_conformance_test.cpp`](../../tests/platform/conformance/platform_conformance_test.cpp) contract | Linked once to the fake adapter and again to MSVC/MinGW Windows or POSIX Linux/Android/macOS implementations |
| ABI and wire layout | Frozen sizes, offsets, enums, callbacks and packet layouts | MSVC/MinGW inspect PE exports; Linux/Android inspect ELF exports, SONAME, dependencies and ABI ceilings; macOS inspects Mach-O exports, both slices and the macOS 11 minimum |
| Installed SDK | Same C11/C++98 consumers and shared/static selection | Native compiler, package layout, runtime loader and toolchain-isolation checks per SDK |
| Vector War gameplay | Shared deterministic state, inputs, checkpoints and rollback oracle | Win32, SDL2 Linux, SDL2 Android and SDL2 macOS hosts add window, input, renderer and lifecycle contracts |
| Native networking | Same peer and Vector War headless protocols and result schema | Local loopback per platform, then ordered cross-platform pairs over ephemeral Tailscale nodes |

Common sources define what must remain identical. Platform wrappers only
select the native adapter, launch mechanism, loader and artifact inspector.
MinGW uses the Windows runtime adapter but remains a separate compiler, ABI,
packaging and interoperability lane.

[`public_api_contract_test.cpp`](../../tests/contract/public_api_contract_test.cpp)
calls the 16 original exports declared by [`ggponet.h`](../../src/include/ggponet.h);
the entry points added since 1.1.0 have their own contracts
(`diagnostics_contract` and the embedder contracts).
It shares one fake-platform production core across every platform build, so
null-session, construction, backend lifecycle, configuration, logging, and
cleanup expectations do not diverge by host or toolchain.

This is complete API *entry-point* coverage, not every combination of backend,
state, and argument. Deeper behavior is divided deliberately:

- the shared API contract covers common wrapper and lifecycle behavior;
- SyncTest and focused core contracts cover rollback and replay;
- native peer tests cover real platform sockets and two-process sessions; and
- native layout fixtures cover the frozen ABI, exports, and packet layout on
  Windows, Linux, MinGW, Android and macOS.

[`platform_conformance_test.cpp`](../../tests/platform/conformance/platform_conformance_test.cpp)
is the single assertion source compiled against the fake, Windows, Linux,
Android and macOS adapters. It exercises clocks, waits, process identity, configuration
defaults, directory handling, endpoints, network lifetime, and UDP lifecycle. All 16
callable platform operations plus socket construction/destruction are linked.
`AssertFailed` is link-checked and invoked only without its UI
(`show_ui` false), because with it the Windows contract opens a modal
diagnostic; platform setup and system-library linkage remain
adapter-specific.

### Validation flow

```mermaid
flowchart TD
    Configure["Configure build<br/>tests enabled"]
    Build["Build GGPO and<br/>registered<br/>fixtures"]
    Portable["Shared portable<br/>core, API and<br/>protocol<br/>contracts"]
    Conformance["Same platform<br/>conformance<br/>source<br/>fake and native"]
    Native["Native SyncTest,<br/>negative cases<br/>and two-process<br/>loopback"]
    Layout["Platform ABI,<br/>exports,<br/>dependencies and<br/>packet layout"]
    Consumers["Install SDK;<br/>compile and link<br/>C11 and C++98<br/>consumers"]
    Capture["Capture<br/>exports,<br/>layouts,<br/>hashes<br/>and<br/>environment"]
    Noise{"Repeated<br/>timing<br/>requested?"}
    Repeat["Repeat<br/>peer pair<br/>and summarize<br/>duration"]
    Evidence["Upload<br/>compatibility<br/>evidence"]

    Configure --> Build
    Build --> Portable
    Build --> Conformance
    Build --> Native
    Build --> Layout
    Native --> Consumers --> Capture
    Portable --> Capture
    Conformance --> Capture
    Layout --> Capture
    Capture --> Noise
    Noise -->|"yes"| Repeat --> Evidence
    Noise -->|"no"| Evidence
```

The diagram shows validation order, not runtime threads. CTest may schedule
independent tests differently when parallel execution is requested.

### Vector War two-layer contracts

Vector War separates platform adapters from gameplay so failures identify the
right ownership boundary:

```mermaid
flowchart TD
    Native["Layer 1<br/>native host<br/>contracts"]
    Shared["Layer 2<br/>shared gameplay<br/>contracts"]
    Session["Application<br/>loopback and<br/>rollback oracle"]

    Native --> Session
    Shared --> Session
```

- The native-host layer runs the selected Windows or POSIX clock and sleep
  implementation and freezes the headless bounds, input, renderer, and
  diagnostics contract. Windows additionally creates a real hidden Win32
  window and validates client bounds, GDI renderer ownership, and diagnostics.
- The shared-gameplay layer runs identical sources and assertions across
  supported platforms. It checks exact two- and four-player cardinal starts, the
  180-frame simulation checkpoints, and canonical state hashing.

These layers do not replace the two-process application fixture. They localize
adapter and gameplay failures before native UDP, prediction, and rollback are
introduced.

### Vector War simulation contract

[`gamestate_contract_test.cpp`](../../tests/vectorwar/gamestate_contract_test.cpp)
advances the real sample simulation for 180 frames using a fixed two-player
input script and explicit 640×480 arena bounds. It validates canonical
checkpoints at frames 1, 30, 60, 90, 120, 150, and 180.

[`VectorWarCanonicalChecksum`](../../src/apps/vectorwar/state_contract.cpp)
hashes explicitly ordered fixed-width integers, booleans, and IEEE-754 double
bits. It excludes native structure padding and the old Win32 `RECT` layout.
This test freezes simulation behavior before the sample host is ported; it does
not exercise GGPO callbacks, UDP, rendering, or interactive input.

### Vector War application loopback

[`VectorWarHeadless`](../../src/apps/vectorwar/headless_main.cpp) supplies the
portable application core with scripted input and no renderer. Two processes
use the production GGPO session, callbacks, native UDP adapter, save/load path,
and frame loop. Player 2 starts submitting after a bounded delay so rollback is
an explicit fixture contract rather than a scheduler accident.

[`run_headless_loopback.py`](../../tests/vectorwar/run_headless_loopback.py)
requires both peers to reach frame 180 and canonical checksum `b3381958`, report
one running event, and record at least one replayed frame. The fixture continues
pumping both sessions before collecting results so late authoritative inputs
can converge.

[`headless_negative.py`](../../tests/vectorwar/headless_negative.py) proves the
runner rejects controlled startup failure, timeout, divergent state, missing
rollback evidence, and dirty shutdown; refuses ports above 65535; and fails a
run whose ready file cannot be written with "cannot write the ready file"
(not on the Android emulator, whose launcher maps every `*_FILE` path to a
writable file on the device). Rendering and interactive input remain
separate frontend contracts.

### Shared deterministic state

[`smoke_session.cpp`](../../tests/smoke/smoke_session.cpp) provides a small
game-owned state, checksum, and the callbacks GGPO needs to save, load, free,
and replay it.

The cross-host result uses `SmokeCanonicalChecksum`: frame, accumulator, and
disconnect flags are serialized as three little-endian 32-bit values before
hashing. [`result_schema.py`](../../tests/e2e/result_schema.py) independently
computes the same state and fixed vectors, avoiding native padding and byte
order as an accidental test contract. The legacy native-memory checksum remains
available to schema-1 loopback results.

```mermaid
flowchart LR
    Inputs["Two integer<br/>inputs"]
    Step["SmokeApply<br/>Inputs<br/>deterministic<br/>state step"]
    State["Frame,<br/>accumulator,<br/>disconnect<br/>flags"]
    Save["save_game_<br/>state<br/>copy and<br/>checksum"]
    Load["load_game_<br/>state<br/>restore copy"]
    Replay["advance_<br/>frame<br/>reapply<br/>synchronized<br/>inputs"]

    Inputs --> Step --> State
    State --> Save
    Load --> State
    State --> Replay --> Step
```

This is a test simulation, not a model of a real game's state or performance.

### Deterministic SyncTest

The platform-named SyncTest fixture, implemented by
[`synctest_smoke.cpp`](../../tests/smoke/synctest_smoke.cpp), creates two
local players and submits fixed inputs for 90 frames. It advances the same
inputs through a direct reference state and through GGPO, then requires:

- equal final state and checksum;
- at least one saved-state load and replayed frame;
- exactly one running event; and
- successful session shutdown.

A pass shows that the callbacks and local rollback path converge. It does not
exercise Winsock, peer negotiation, or process timing.

The same fixture also builds as `fake_platform_synctest`, linking the production
rollback sources to [`platform_fake.cpp`](../../tests/platform/fake/platform_fake.cpp)
instead of the Windows adapter. `fake_platform_contract` separately checks
virtual time, configuration fallbacks, endpoint representation, would-block
results, scripted socket-open failure, close behavior, and balanced network
lifetime calls.

### Two-process loopback

[`run_peer_smoke.py`](../../tests/smoke/run_peer_smoke.py) reserves two ephemeral
localhost ports and launches two copies of the native
[`peer_smoke.cpp`](../../tests/smoke/peer_smoke.cpp) executable. Each process owns
one local player and treats the other as remote.

```mermaid
sequenceDiagram
    participant Runner as Python<br/>runner
    participant A as Peer A<br/>process
    participant B as Peer B<br/>process

    Runner->>A: Start<br/>player 1<br/>on port A
    Runner->>B: Start<br/>player 2<br/>on port B
    A->>B: GGPO sync<br/>request<br/>over UDP
    B->>A: GGPO sync<br/>reply<br/>over UDP
    loop Until frame 180
        A->>B: Local input<br/>and acknow<br/>ledgements
        B->>A: Local input<br/>and acknow<br/>ledgements
        A->>A: Predict,<br/>restore and<br/>replay as<br/>needed
        B->>B: Predict,<br/>restore and<br/>replay as<br/>needed
    end
    A-->>Runner: Frame,<br/>checksum and<br/>callback<br/>counts
    B-->>Runner: Frame,<br/>checksum and<br/>callback<br/>counts
    Runner->>Runner: Require equal<br/>frame and<br/>checksum
```

A pass establishes real platform socket and two-peer behavior on one machine.
It does not establish Internet/NAT behavior, loss tolerance, spectators, more
than two players, or interoperability between operating systems.

### Negative peer contracts

[`peer_runner_negative.py`](../../tests/smoke/peer_runner_negative.py) launches
the real peer fixture with one controlled test-only fault at a time. It requires
the runner to reject startup failure, bounded timeout, divergent checksums, and
shutdown failure with the matching diagnostic. The fault variable is removed
from ordinary peer environments, so these cases cannot weaken positive smoke
tests.

### Embedder contracts

Unreleased. Run `ctest --test-dir build -R confirmed_input_contract -V` with UDP
ports 54826 and 54827 available. The pass marker requires 3,000 confirmed pairs and
final agreement. The test reproduces rejection of a native late spectator and
checks a separate application replay. Its local readers do not model a network.
Run `ggpo_confirmed_input 54826 off` as a no-listener control.

[`embedder_contracts.py`](../../tests/smoke/embedder_contracts.py) states, as
tests, the behaviors the
[embedder support plan](../planning/2026-12-14-embedder_support/PRD.md)
delivers. Each runs real peer processes and is registered with an
expectation:

- `--expect master-failure` passes only when the specific failure measured on
  the unfixed code is seen. A contract keeps this until its fix lands.
- `--expect pass` requires the planned behavior. The milestone that fixes a
  contract switches its registration to this.

Any other outcome fails in both modes, so a broken harness is never mistaken
for the known bug.

When the outcome differs from the expectation, the harness also prints its
evidence: for each peer pair, both peers' output, their result JSON and the
error, if any; for SyncTest, the fixture's output. A run that ends as
expected prints only the one-line summary.

```text
embedder-contract close-notice: unexpected: the observer never reported the disconnect (expected master-failure)
--- peer pair, 180 frames ---
peer-smoke: player=1 ...
results: [{"closed_at_ms": ..., ...}, {"disconnect_seen": false, ...}]
error: none
```

| Contract | Scenario | Unfixed behavior (`master-failure`) |
| --- | --- | --- |
| `delay-increase` | Player 1 raises its frame delay from 0 to 3 at frame 200 | The sender stops in the `udp_proto.cpp` assertion, or the peers desync |
| `max-delay-raise` | Both peers set `GGPO_SMOKE_MAX_DELAY=60`; player 1 raises its frame delay from 0 to 60 at frame 200 | The 64-frame unacknowledged history fills, the sender drops the peer and the two finish with different checksums |
| `close-notice` | Player 1 closes its session; player 2 must report `GGPO_EVENTCODE_DISCONNECTED_FROM_PEER` well before the 5000 ms disconnect timeout | Player 2 sees the disconnect only when the timeout expires (about 4.9 s) |
| `no-input-disconnect` | Player 1 completes the handshake and leaves before its first input, three ways: it vanishes (1000 ms disconnect timeout), it closes its session (goodbye), or player 2 drops it with `ggpo_disconnect_player` once the prediction window is full. Player 2 must report one disconnect, reach frame 120 and match a reference where player 1 was disconnected from frame 0 | Player 2 stops in the `sync.cpp` `FindSavedFrameIndex` assertion: the backend asks to roll back to frame -1, which is never saved |
| `synctest-mismatch` | A SyncTest session whose checksum is salted from frame 30 | The mismatch is reported and the session runs on, but two log files per frame land in `synclogs/` |

Registered as `pass` (fixed): `delay-increase` (M1),
`synctest-mismatch` (M2: the mismatches are counted by
`ggpo_get_synctest_result` and no `synclogs/` files are written by default)
and `close-notice` (M3: the observer reports the disconnect within a round
trip), on every platform including Windows. `close-notice` also fails if the
observer counted the disconnect as unexpected during play; the fixture
records its `unexpected_disconnects` when the frame loop ends.
`no-input-disconnect` was added with its fix (#43,
[no_input_disconnect](../planning/2026-11-26-no_input_disconnect/PRD.md)):
registered as `master-failure` in the commit that reproduces the crash, then
as `pass`. It passes only if all three cases pass. `max-delay-raise` was
added with its fix in audit pass 4 and runs on the app peer build, since
`ggpo_set_max_frame_delay` is a 1.1.0 entry point the plain fixture keeps
out for the Windows compatibility gate.

The peer fixture takes these options from the environment; ordinary runs set
none of them:

| Variable | Effect |
| --- | --- |
| `GGPO_SMOKE_DELAY_AT=FRAME:DELAY` | Calls `ggpo_set_frame_delay` with `DELAY` at `FRAME` |
| `GGPO_SMOKE_MAX_DELAY=N` | Calls `ggpo_set_max_frame_delay` with `N` before play. Only the `<platform>_app_peer_smoke` build accepts it |
| `GGPO_SMOKE_CLOSE_ROLE=close\|observe` | `close` closes the session after the frame loop; `observe` keeps running and records when the disconnect arrives (`closed_at_ms`, `disconnect_seen`, `disconnect_at_ms` in the result) |
| `GGPO_SMOKE_DISCONNECT_TIMEOUT_MS` | Disconnect timeout the close contract measures against |
| `GGPO_SMOKE_NO_INPUT_ROLE=leave\|quit\|stay\|drop` | `leave` waits until the other peer is playing (its `local_frames_behind` in `ggpo_get_network_stats` goes above 0), then exits without an input and without closing; `quit` closes its session at that point instead; `stay` plays its frames alone; `drop` also calls `ggpo_disconnect_player` once the prediction window is full and a second has passed. The result adds `reference_checksum`, the state with the other player disconnected from frame 0. `stay` and `drop` install a diagnostic handler, so only the `<platform>_app_peer_smoke` build accepts them |
| `GGPO_SMOKE_APP_MESSAGES=on\|off` | `on` enables application messages for the remote player and sends one every 30 frames; `off` sends without enabling and expects `INVALID_REQUEST`. Only the `<platform>_app_peer_smoke` build reads it |

The `app-messages`, `no-input-disconnect` and `max-delay-raise` contracts run a separate `<platform>_app_peer_smoke` build
of the peer fixture. The plain peer fixture calls only the original API,
because the [frozen baseline](#msvc-frozen-baseline) runs it against the
baseline DLL, where an executable importing the new functions would not load.

### Cross-platform E2E

[`cross-platform-e2e.yml`](../../.github/workflows/cross-platform-e2e.yml)
automates ordered Linux, Windows, MinGW, Android and macOS role assignments
on GitHub-hosted runners. The generic fixture and Vector War run the pairings
in the [scenario matrix](CrossPlatformTesting.md#scenario-matrix); Vector War
only where that sample builds (not MinGW). Every assignment runs
from the same source SHA for 180 deterministic frames:

- `ggpo_peer_smoke` isolates the public GGPO session and transport contract.
- `VectorWarHeadless` adds the real sample's callbacks, state, frame loop,
  scripted input, rollback, and shutdown path.

```mermaid
flowchart LR
    P1["Player 1<br/>native runner"]
    P2["Player 2<br/>native runner"]
    UDP["Production GGPO<br/>UDP session"]
    Control["Authenticated<br/>test control"]
    Results["Canonical state<br/>and lifecycle<br/>results"]
    Oracle["Independent<br/>Python oracle"]

    P1 <--> UDP
    UDP <--> P2
    P2 --> Control --> P1
    P1 --> Results
    P2 --> Results
    Results --> Oracle
```

The role-1 runner publishes a run- and scenario-bound endpoint through a
transient GitHub Deployment. [`host_agent.py`](../../tests/e2e/host_agent.py)
accepts only authenticated lifecycle operations; production GGPO data still
travels directly over UDP. At frame 180, both peers keep pumping GGPO and
publishing frame/checksum snapshots. The coordinator releases the finalize
markers only when both snapshots match the independent expected state; merely
reaching frame 180 can still leave predicted inputs awaiting correction.

[`result_schema.py`](../../tests/e2e/result_schema.py) retains schema-1
compatibility and validates schema 2. The latter requires matching run/session
identity, expected platform roles, independent oracle checksum, one running
event, no unexpected disconnect, clean session close, and zero exit status.
Since 1.1.0 each peer also writes `build_platform`, the platform it was
compiled for, which must match its role's `platform` (until then `platform`
only echoed what the harness set, so a wrong binary passed); the local
loopback, which names both roles `linux` on every host, skips that check.
The generic fixture uses its independently advanced integer-state oracle;
Vector War uses the frozen 180-frame application checksum `b3381958`.

### Public multi-platform game

[`public-multiplatform-game.yml`](../../.github/workflows/public-multiplatform-game.yml)
launches one native peer per runtime platform. Windows uses MSVC because Vector
War is not built with MinGW; MinGW remains covered by SDK, ABI, generic-peer and
pairwise interoperability tests. Every configured peer joins the
same run-scoped lobby through the DuckDNS production name and request
`--relay-only`, proving that the deployed OCI relay carries the game.

```mermaid
flowchart TD
    DNS["DuckDNS<br/>production<br/>name"]
    Relay["OCI lobby<br/>and relay"]
    Linux["Linux<br/>peer"]
    Windows["Windows<br/>MSVC peer"]
    Android["Android<br/>peer"]
    MacOS["macOS<br/>peer"]
    Result["Frame 180<br/>equal state<br/>relay routes"]

    DNS --> Relay
    Linux <--> Relay
    Windows <--> Relay
    Android <--> Relay
    MacOS <--> Relay
    Linux --> Result
    Windows --> Result
    Android --> Result
    MacOS --> Result
```

Before launching any peer, the workflow freshly resolves the hostname and
sends a protocol version probe. In `optional` mode an absent server produces a
clearly reported neutral skip. In `required` mode, or after any peer starts, an
unavailable server, missing platform, non-relay route, incomplete frame count,
state divergence, absent rollback replay or nonzero process exit fails the
gate. A successful `master` apply invokes required mode; manual runs default to
optional mode.

The result proves multi-platform interoperability and convergence, not an
independent multiplayer gameplay oracle. Pairwise schema-2 E2E supplies the
independent oracle, while the namespace NAT suite supplies controlled direct,
fallback and impairment coverage.
[`validate_manifest.py`](../../tests/e2e/validate_manifest.py) rejects a run
unless every required generic and Vector War scenario for Linux, Windows,
MinGW, Android and macOS produces a passing role-2 report.
[`compare_peer_results.py`](../../tests/smoke/compare_peer_results.py) exposes
that validator for standalone result files. Wine is not native Windows
interoperability evidence.

See [Native cross-platform qualification](CrossPlatformTesting.md) for the
complete scenario matrix, build artifacts, control/data boundaries, completion
protocol, security model, failure contracts, evidence, and execution guide.

The trusted-only [native E2E workflow](../../.github/workflows/cross-platform-e2e.yml)
builds static Release peers on their native runners. It joins ephemeral
Tailscale nodes with a commit-pinned action, executes the required ordered
Linux, Windows, MinGW, Android and macOS roles, uploads per-role evidence, and rejects
a missing, duplicate, or failed scenario in an unconditional final job. It runs for
same-repository PRs when the repository owner triggered the run
(`github.actor`), trusted `master` pushes, and manual dispatch; fork PRs and
runs triggered by anyone else skip those jobs.

### Matchmaking and hole punching

Internet play is tested in three layers, all without a cloud account:

```mermaid
flowchart LR
    Unit["Unit<br/>server rules;<br/>codec vs shared<br/>vectors;<br/>probes; selector<br/>(fake clock)"]
    Proxy["Proxy loopback<br/>real server,<br/>path proxies,<br/>GGPO stand-in"]
    Sessions["Session loopback<br/>real server,<br/>real Vector War,<br/>frozen checksum"]
    Unit --> Proxy --> Sessions
```

- The server and the C++ client decode the same
  [`protocol_vectors.json`](../../services/matchmaking/protocol_vectors.json);
  the C++ checks are generated from it at build time.
- On loopback every pair can go direct, so the loopback tests prove the
  switch, data flow on both routes, and that the proxy changes nothing in the
  game's result.
- NAT behavior is a fourth layer, outside CTest:
  [`nat-traversal.yml`](../../.github/workflows/nat-traversal.yml) runs
  [`run_nat_matrix.py`](../../tests/nat/run_nat_matrix.py) on a hosted Linux
  runner. Each player sits behind an emulated router in its own network
  namespace (cone NAT is `MASQUERADE`, symmetric NAT adds `--random-fully`,
  and the router drops unsolicited inbound UDP like a home router). Every
  scenario must reach the expected checksum and route per pair:

  | Scenario | Expected route |
  | --- | --- |
  | cone-cone | direct |
  | symmetric-symmetric | relay |
  | cone-symmetric | relay (recorded; one-sided symmetric is not punched) |
  | same-lan (two players behind one router) | direct, over LAN addresses |
  | three-players-mixed (cone, cone, symmetric) | cone pair direct, pairs with the symmetric player relay |
  | four-players-mixed (two cone, two symmetric) | cone pair direct; restrictive pairs remain available through the relay |
  | impaired-cone-cone (delay, jitter, loss and reordering) | measured direct or relay path, match converges |
  | direct-cut-mid-match (direct path dropped at 8 s) | falls back to the relay, match finishes |
  | server-lost-while-direct (server killed at 8 s) | stays direct, match finishes |

  Timed scenarios set `VW_HEADLESS_FRAME_MS=16` so the headless match lasts
  long enough for the event. The aggregate check is `Complete NAT traversal
  checks`. Run it locally only on a disposable Linux VM: it needs root and
  creates namespaces.
- The path-filtered `Infrastructure` workflow runs Terraform `fmt`, `validate`,
  mocked `terraform test`, `tflint`, server tests and a multi-arch image smoke.
  Trusted owner pull requests then run a real cloud plan with the image digest
  pinned in `infra/terraform/envs/prod/variables.tf`, so the plan shows what
  merging would change (since 2026-12-22; before, a placeholder digest made
  every plan replace the server); the separate image lane builds and
  smoke-tests the candidate. Matching `master` merges publish the image, apply
  Terraform with the pinned digest, verify DuckDNS plus a lobby answer, then require one
  public Linux/Windows/Android/macOS relay match. Its aggregate is
  `Complete infrastructure checks`.
- **Deploy matchmaking server** remains manually dispatchable for explicit
  `plan`, `apply` and `destroy`; `destroy` also clears the DuckDNS record.

Design and safety rules: [Matchmaking](Matchmaking.md).

### CI gating and labels

Every workflow's triggers and job graph are in [CI workflows](CIWorkflows.md).

[`classify-changes.yml`](../../.github/workflows/classify-changes.yml) keeps
documentation-only changes (`doc/**`, `docs/**`, and Markdown files) on a
lightweight path. Compatibility workflows still report their check state, but
skip build, emulator, and E2E matrices. Manual dispatch always runs the full
suite.

Pull-request runs of the compatibility and native E2E workflows share one
concurrency group per PR: a new push cancels the superseded run, so runners
only work on the latest commit. Cancelled E2E roles still run their
`if: always()` steps (Tailscale logout, Windows firewall rules, evidence
upload), but not the rendezvous cleanup inside the role's script, so each
workflow's final job deletes any rendezvous deployment the run left behind.
That job checks out the tree and cleans up first, on cancellation too, and a
cleanup error never fails it (since 1.1.0). Runs on `master` and manual dispatches are not
cancelled once started (GitHub still replaces one waiting to start when a
newer run joins its group); release packaging and sanitizer qualification have no
concurrency group.

The `master` ruleset requires one stable aggregate check per workflow rather
than individual lanes: `Complete Linux compatibility`, `Complete MinGW
compatibility`, `Complete Windows compatibility`, `Complete Android
compatibility`, `Complete macOS compatibility`, `Complete native E2E matrix`,
and `Complete NAT traversal checks`. A second ruleset requires the owner's
approving review on other accounts' pull requests ([Owner approval](CIWorkflows.md#owner-approval)).
Each aggregate covers every lane of its workflow. Individual matrix lanes cannot
be required directly: a lane skipped on a documentation-only change never
reports its expanded name, so the requirement would wait forever. Each aggregate
passes without running its expensive lanes for a documentation-only change; for
a code change, any missing, skipped, or failed lane, or a failed change
classifier, makes it fail, and since audit pass 6 so does a stacked pull
request, whose lanes are all skipped; the exceptions are macOS jobs GitHub gave no runner and,
since 1.1.0, macOS jobs of a run the owner cancelled by hand (see
[Missing macOS runners](CIWorkflows.md#missing-macos-runners)). One exception
is not a lane: on a pull request whose run the repository owner did not
start (any fork pull request, for one), every native E2E job is skipped,
`Complete native E2E matrix` included, because the pairs need repository
secrets; GitHub counts that skipped check as passing. Such a pull request
still needs the owner's approving review, and the `master`
run after the merge runs the full matrix.

With `BUILD_TESTING=ON` and the default `GGPO_RUN_TESTS_ON_BUILD=ON`, the
`ggpo_check` target runs these tests as part of the normal build. Packaging or
consumer-only builds can disable execution explicitly.

CTest labels select contract families without changing their stable names:

```bash
ctest --test-dir build -L portable --output-on-failure
ctest --test-dir build -L native --output-on-failure
ctest --test-dir build -L abi --output-on-failure   # public/packet layout and export fixtures
```

Since 1.1.0 every test registered under a fixed name or a platform prefix has
a label, the `cross_host_*` contracts (`portable` and `e2e`) and
`<platform>_peer_schema2_loopback` (`native` and `network`) included, so `-L`
selections run them; [`test_test_labels.py`](../../.github/ci/tests/test_test_labels.py) keeps
a new test from landing without one.

### Evidence and interpretation

[`capture_windows_compatibility_baseline.ps1`](../../scripts/ci/capture_windows_compatibility_baseline.ps1)
records:

- public and packet layout reports;
- normalized and raw DLL exports for shared builds;
- CMake configuration and source identity;
- built-artifact sizes and SHA-256 values; and
- optional repeated loopback results and elapsed-time summary.

Hashes identify the exact artifacts; different Debug/Release or shared/static
hashes are expected. Repeated duration is a noise measurement for designing
later A/B comparisons, not a performance threshold. Runtime compatibility is
established by the frame, checksum, callback, and lifecycle assertions.

### Current limits and follow-ups

- No spectator or disconnect/resume automated session exists. Matchmaking
  loopback covers 2, 3 and 4 players; the NAT matrix covers mixed four-player
  routing and a paced latency/jitter/loss/reordering scenario.
- The NAT matrix models symmetric NAT but not a real carrier-grade provider.
  Real home, mobile and carrier-grade networks are covered only by manual
  trials: on 2026-11-18 a Linux desktop and an Android phone on one LAN
  played direct while a macOS player in another country joined through the
  relay.
- Only the [public multi-platform game](#public-multi-platform-game) reaches
  the deployed server, and it forces every pair onto the relay; hole punching
  across the public Internet is not tested automatically. Every other
  matchmaking test uses a server on the runner.
- The automated matrix covers native Linux, Windows, MinGW, Android and macOS
  peers, but not SteamOS hardware.
- The cross-platform E2E workflow remains a clean-link test; deterministic
  impairment belongs to the Linux namespace NAT workflow.
- macOS runs the library, its tests, Vector War's GUI contracts, generic and
  Vector War E2E pairs against Linux, Windows, Android and itself, and plays the
  public game as the fourth player; macOS 11–14 are covered only by
  build-time checks.
- Android ASan+UBSan is scheduled on an x86_64 emulator; Linux Clang and MSVC
  sanitizer configurations remain in the same qualification workflow.
- Android physical devices are not yet part of required CI; current device
  semantics use API 21/API 35 x86_64 emulators plus native ARM execution.

The focused core, API, protocol, and platform suites are tracked by the
[shared-core testing plan](../planning/2026-11-07-shared_core_testing_ci/TECH_PLAN.md).

The platform-extraction plan tracks those additions in the
[technical plan](../planning/2026-11-06-platform_agnostic_core/TECH_PLAN.md) and
[progress ledger](../planning/2026-11-06-platform_agnostic_core/PROGRESS.md).
Return to the [architecture overview](Overview.md).
