# Build architecture

## Contents

- [Build outputs](#build-outputs)
- [Build graph](#build-graph)
- [Linux container](#linux-container)
- [Configuration options](#configuration-options)
- [SDK source composition](#sdk-source-composition)
- [Vector War](#vector-war)
- [Install layout](#install-layout)
- [Release packages](#release-packages)
- [Platform status](#platform-status)

## Build outputs

The root [`CMakeLists.txt`](../../CMakeLists.txt) configures two independent
products. [`src/CMakeLists.txt`](../../src/CMakeLists.txt) builds the SDK library;
[`src/apps/vectorwar/CMakeLists.txt`](../../src/apps/vectorwar/CMakeLists.txt)
builds the Vector War sample for every platform.

| Product | CMake target | Inputs | Output |
| --- | --- | --- | --- |
| GGPO SDK | `GGPO_shared`, `GGPO_static` | Public header, backends, sync core, UDP protocol, platform source | Shared and/or static library |
| Vector War core | `VectorWarCore`, `VectorWarNet` | Portable game state, GGPO session, matchmaking and path selection | Static libraries shared by every frontend |
| Vector War | `VectorWar` | Win32/GDI frontend on Windows; SDL2 frontend on Linux and macOS | Windows executable, Linux executable, `VectorWar.app` on macOS |
| Vector War (Android) | `VectorWarAndroid` | SDL2 frontend with touch controls, built by the Gradle project | `libmain.so` inside the APK |
| Vector War headless | `VectorWarHeadless` | The same core without a window; used by tests and CI peers | Command-line executable |

## Build graph

```mermaid
flowchart TD
    Root["Root<br/>CMakeLists.txt<br/>options and<br/>project"]
    SDKList["src/<br/>CMakeLists.txt<br/>GGPO library<br/>target"]
    Sources["src/<br/>CMakeSources<br/>.cmake<br/>portable SDK<br/>inventory"]
    Public["src/include/<br/>ggponet.h<br/>public API"]
    Core["Backends,<br/>sync, input,<br/>poll and UDP<br/>sources"]
    Platform{"Supported<br/>platform layer?"}
    Windows["platform/<br/>windows/<br/>Platform.cmake<br/>Windows source,<br/>defines and libs"]
    Linux["platform/linux/<br/>Platform.cmake<br/>POSIX source<br/>and flags"]
    Android["platform/android/<br/>Platform.cmake<br/>POSIX source,<br/>NDK flags"]
    Apple["platform/apple/<br/>Platform.cmake<br/>POSIX source,<br/>macOS 11 checks"]
    Unsupported["Configuration<br/>error<br/>unsupported<br/>platform"]
    Library["GGPO libraries<br/>shared and<br/>static"]
    SampleList["Vector War<br/>CMakeLists.txt"]
    Sample["VectorWar<br/>Win32 or SDL2<br/>frontend"]
    Headless["VectorWarHeadless"]

    Root -->|"GGPO_BUILD_<br/>SDK"| SDKList
    SDKList --> Sources
    Sources --> Public
    Sources --> Core
    Sources --> Platform
    Platform -->|"Windows"| Windows
    Platform -->|"Linux"| Linux
    Platform -->|"Android"| Android
    Platform -->|"Darwin"| Apple
    Platform -->|"Other"| Unsupported
    Public --> Library
    Core --> Library
    Windows --> Library
    Linux --> Library
    Android --> Library
    Apple --> Library
    Root -->|"GGPO_BUILD_<br/>VECTORWAR"| SampleList
    SampleList --> Library
    SampleList --> Sample
    SampleList --> Headless
```

The root selects exactly one supported platform layer. The incomplete legacy
Unix source was replaced by the Linux adapter. See [Portability](Portability.md).

## Linux container

[`docker/linux/Dockerfile`](../../docker/linux/Dockerfile) is the Linux build
environment source of truth for developers and CI (Ubuntu 24.04). The release
SDK is built in [`docker/linux-release/Dockerfile`](../../docker/linux-release/Dockerfile)
(Ubuntu 22.04) instead; see [Release packages](#release-packages).
[`build_in_container.py`](../../scripts/linux/build_in_container.py) builds that
image locally and runs configure, build, CTest, install-consumer, and ABI audits.

```bash
python3 scripts/linux/build_in_container.py \
  --compiler gcc --packages \
  --out build/linux-gcc
```

CI builds the same Dockerfile with layer caching. To reproduce the release
SDK, add `--dockerfile docker/linux-release/Dockerfile --image ggpo-linux-release:local --max-glibc 2.35`
(GCC only; without its own `--image` tag the release image replaces the
default `ggpo-linux-ci:local`).

## Configuration options

Building GGPO needs CMake 3.13 or newer (since 1.1.0; the MinGW static runtime
uses `target_link_options`). The install commands in the
[Developer Guide](../DeveloperGuide.md) use `cmake --install`, which needs
CMake 3.15. Only `Debug` and `Release` configurations exist;
a single-config generator (Ninja, Makefiles) without `CMAKE_BUILD_TYPE`
builds `Release` since 1.1.0 (1.0.0 left the type empty, unoptimized).
Since 1.1.0 the build configures without deprecation warnings on CMake 4 (the
tests find Python with `FindPython3`), and on CMake 3.15 or newer the MSVC
runtime follows `CMAKE_MSVC_RUNTIME_LIBRARY` (policy `CMP0091`).

Declared in the [root build file](../../CMakeLists.txt), except `GGPO_BUILD_SHARED` and `GGPO_BUILD_STATIC` ([`src/CMakeLists.txt`](../../src/CMakeLists.txt)) and `BUILD_TESTING` (CMake's `CTest` module):

| Option | Default | Effect |
| --- | ---: | --- |
| `GGPO_BUILD_SDK` | `ON` | Adds the GGPO library targets; `OFF` builds Vector War against an installed SDK (`find_package(GGPO)`, since 1.1.0) |
| `GGPO_BUILD_VECTORWAR` | `ON` (`OFF` for MinGW and when embedded) | Adds the portable Vector War core and headless fixture |
| `GGPO_BUILD_VECTORWAR_GUI` | `ON` | Adds the Win32, Linux SDL2, Android SDL2 or macOS SDL2 (`VectorWar.app`) interactive frontend; disable for SDL-free headless builds |
| `GGPO_VECTORWAR_MATCHMAKING_HOST` | empty | Server prefilled on the Vector War start screen (declared in [`src/apps/vectorwar/CMakeLists.txt`](../../src/apps/vectorwar/CMakeLists.txt)); the APK takes `-PmatchmakingHost=`. Release builds set it to the public DuckDNS server |
| `GGPO_ANDROID_SDL2_SOURCE_DIR` | empty | SDL2 source tree for the Vector War APK's native build; the Gradle project sets it from `-PsdlDir` or `SDL2_SOURCE_DIR` (see the [Developer Guide](../DeveloperGuide.md#run-the-standalone-vector-war-sample)) |
| `BUILD_SHARED_LIBS` | unset | Unset builds both libraries; `ON` builds only shared, `OFF` only static. Since 1.1.0 a change in an existing build directory resets the two options below, even if one is passed in the same configure |
| `GGPO_BUILD_SHARED` | both / from `BUILD_SHARED_LIBS` | Builds `GGPO_shared` (`GGPO.dll` + `GGPO.lib`, `libGGPO.so`) |
| `GGPO_BUILD_STATIC` | both / from `BUILD_SHARED_LIBS` | Builds `GGPO_static` (`libGGPO.lib`, `libGGPO.a`) |
| `BUILD_TESTING` | `ON` | Registers the tests and builds their programs; `OFF` produces only the SDK (and Vector War) |
| `GGPO_BUILD_TESTS` | `ON` (`OFF` when embedded) | GGPO's own tests, when `BUILD_TESTING` is on (since 1.1.0) |
| `GGPO_RUN_TESTS_ON_BUILD` | `ON` (`OFF` when cross-compiling, e.g. Android, or embedded) | Runs the platform's self-contained CTests in the default build |
| `GGPO_INSTALL` | `ON` (`OFF` when embedded) | Generates the install rules (since 1.1.0) |
| `GGPO_INSTALL_LIBDIR` | `lib` | Library and CMake package directory under the install prefix; the RPM is packed with `lib64` (since 1.1.0) |
| `CMAKE_MSVC_RUNTIME_LIBRARY` | CMake's default (`/MD`, `/MDd` in Debug) | MSVC C runtime; `MultiThreaded` builds `/MT` (since 1.1.0; 1.0.0 forced `/MD` in Release) |

"Embedded" means added with `add_subdirectory` by another project. Since
1.1.0 GGPO then builds the library alone and leaves the parent's build type,
configuration types, install prefix, CTest and CPack settings alone; the
[Developer Guide](../DeveloperGuide.md#add-ggpo-to-another-cmake-project)
describes it.

The libraries are built with hidden symbol visibility and position-independent
code since 1.1.0: the ELF and Mach-O shared libraries export only the
`ggpo_*` functions marked `GGPO_API`, as the Windows DLL does, and `libGGPO.a`
links into shared libraries. MSVC builds no longer use `/GL` (whose objects
tie a static library to the exact toolset) or `/GS-` (which turns off stack
cookies).

On Windows, configure with the Visual Studio 2022 generator as in the
[Developer Guide](../DeveloperGuide.md#msvc-build-from-source).
[`configure_windows.cmd`](../../configure_windows.cmd) and
[`appveyor.yml`](../../appveyor.yml) are kept from the original GGPO: the
script generates a Visual Studio 2019 x64 solution, for the static library
unless `GGPO_SHARED_LIB=on` is set (it passes `-DBUILD_SHARED_LIBS`), and
neither is part of the GitHub Actions CI or the release.

## SDK source composition

[`src/CMakeSources.cmake`](../../src/CMakeSources.cmake) groups sources by role:

| Group | What it contributes | Representative artifacts |
| --- | --- | --- |
| Core | Inputs, queues, saved state, polling, logging, and time synchronization | [`sync.cpp`](../../src/lib/ggpo/sync.cpp), [`input_queue.cpp`](../../src/lib/ggpo/input_queue.cpp), [`timesync.cpp`](../../src/lib/ggpo/timesync.cpp) |
| Network | UDP socket, wire messages, reliability, and peer state | [`udp.cpp`](../../src/lib/ggpo/network/udp.cpp), [`udp_proto.cpp`](../../src/lib/ggpo/network/udp_proto.cpp), [`udp_msg.h`](../../src/lib/ggpo/network/udp_msg.h) |
| Backends | Peer-to-peer, spectator, and deterministic sync-test sessions | [`backends`](../../src/lib/ggpo/backends) |
| Platform | Selected separately from the portable inventory | [Windows](../../src/platform/windows/Platform.cmake), [Linux](../../src/platform/linux/Platform.cmake), [Android](../../src/platform/android/Platform.cmake), [Apple](../../src/platform/apple/Platform.cmake) |
| Public | C-compatible integration contract | [`ggponet.h`](../../src/include/ggponet.h) |

Only `src/include` is public. Internal headers remain private to the SDK target.
In-tree and installed consumers link the `GGPO::GGPO` target.

## Vector War

Vector War is a reference integration, not part of the public SDK contract. A
portable core is shared by every frontend:

- [`vectorwar.cpp`](../../src/apps/vectorwar/vectorwar.cpp) integrates the API
  and separates game state from rendering.
- [`gamestate.cpp`](../../src/apps/vectorwar/gamestate.cpp) advances the sample
  simulation, with cos/sin from a fixed table
  ([`vw_trig.h`](../../src/apps/vectorwar/vw_trig.h)) so every platform agrees.
- [`matchmade.cpp`](../../src/apps/vectorwar/matchmade.cpp) and
  [`net/`](../../src/apps/vectorwar/net) handle matchmaking, hole punching and
  the relay.

Frontends: Windows uses [`main.cpp`](../../src/apps/vectorwar/main.cpp) (the
Win32 message loop) with
[`gdi_renderer.cpp`](../../src/apps/vectorwar/gdi_renderer.cpp) and
[`ggpo_perfmon.cpp`](../../src/apps/vectorwar/ggpo_perfmon.cpp) (network
statistics); Linux, macOS and Android use the SDL2 host in
[`sdl_main.cpp`](../../src/apps/vectorwar/sdl_main.cpp) and
[`sdl_renderer.cpp`](../../src/apps/vectorwar/sdl_renderer.cpp); tests and CI
peers use [`headless_main.cpp`](../../src/apps/vectorwar/headless_main.cpp).
On macOS, SDL2 comes from
[`build_sdl2.sh`](../../scripts/macos/build_sdl2.sh) (pinned source, static,
universal) and the app is a bundle with its own `Info.plist` and icon.

See [Vector War](VectorWar.md) for the end-to-end build and runtime walkthrough.

## Install layout

The SDK install rules in [`src/CMakeLists.txt`](../../src/CMakeLists.txt) place:

```text
<prefix>/
├── include/ggponet.h
├── bin/GGPO.dll                  # Windows shared library (MSVC)
├── lib/GGPO.lib                  # MSVC import library for GGPO.dll
├── lib/libGGPO.lib               # MSVC static library
├── bin/libGGPO.dll               # Windows shared library (MinGW)
├── lib/libGGPO.dll.a             # MinGW import library for libGGPO.dll
├── lib/libGGPO.a                 # MinGW, Linux, Android and macOS static library
├── lib/libGGPO.so.1              # Linux shared library (with libGGPO.so links)
├── lib/libGGPO.so                # Android shared library (plain name, no version)
├── lib/libGGPO.1.dylib           # macOS shared library (with libGGPO.dylib link)
├── lib/cmake/GGPO/               # CMake package and target exports
└── share/GGPO/                   # license and README (links to the release on GitHub)
```

The RPM puts `lib/` at `/usr/lib64` (`GGPO_INSTALL_LIBDIR=lib64`, since
1.1.0), the directory lib64 systems' loaders search; the DEB and the tarball
keep `lib/`.

Windows names depend on the toolchain (`MSVC` vs `MINGW`), never on `WIN32`
alone. A MinGW `libGGPO.dll` is linked with `-static`, embedding libgcc,
libstdc++ and winpthread. `GGPOConfig.cmake` records the building toolchain
(`GGPO_TOOLCHAIN`: `msvc`, `mingw`, `android` or `gnu` for Linux and macOS)
and rejects a consumer built with a different one: MSVC against MinGW, or
Android against a host build.

Each built flavor installs its own export, `GGPOSharedTargets.cmake` or
`GGPOStaticTargets.cmake`. [`GGPOConfig.cmake`](../../src/cmake/GGPOConfig.cmake.in)
loads whichever exist and provides:

| Target | Resolves to |
| --- | --- |
| `GGPO::shared` | The shared library; carries `GGPO_SHARED_LIB` on Windows |
| `GGPO::static` | The static library |
| `GGPO::GGPO` | Shared when installed, otherwise static; `GGPO_USE_STATIC=ON` selects static and `OFF` requires shared |

`find_package(GGPO CONFIG REQUIRED COMPONENTS shared static)` fails when a
requested flavor is missing. Inside the source tree, `GGPO::GGPO` follows the
same rule. [`verify_consumers.py`](../../tests/consumer/verify_consumers.py)
checks every combination against an installed SDK; see the
[Developer Guide](../DeveloperGuide.md#link-ggpo-into-an-application) for
application usage.

## Release packages

Pushing a final tag such as `v1.1.0`, or a prerelease tag such as
`v1.1.0-rc.1`, runs the
[`Package release SDK`](../../.github/workflows/release-packages.yml) workflow.
The tag must match the version declared by the root [`project()`](../../CMakeLists.txt).
No prerelease tag has been used. The Windows, MinGW, Android and macOS
archives take the tag's name, while the Linux packages are named and
versioned from `project()`, so on a prerelease tag they would carry the final
version (decision D11 in the
[audit trio](../planning/2026-12-22-audit_pass_2/TECH_PLAN.md#decisions)).

The workflow builds Windows x64 and x86 SDKs for MSVC and MinGW-w64, one Linux
x86-64 SDK, and one Android SDK for API 21 and newer containing arm64-v8a,
armeabi-v7a, and x86_64.
Each ABI prefix contains both shared and static libraries. MinGW
zips end in `-mingw.zip` and carry `share/GGPO/TOOLCHAIN.txt`; since 1.1.0
they are flat like the MSVC zips (1.0.0 wrapped them in a folder named after
the archive); validation
rejects `.lib` files in MinGW zips and `.a` files in MSVC zips. The Android
SDK is built with a pinned NDK, r27 LTS (`27.3.13750724`), with 16 KB page
alignment; `TOOLCHAIN.txt` at the archive root records it, and validation
builds the installed consumers for every ABI and linkage from the extracted
archive with that NDK, the minimum it supports. It also publishes standalone interactive Vector War archives
for Windows x64/x86 and Linux x86-64, a multi-ABI Android APK (a debug-signed build), and a universal
macOS app. Windows
publishes ZIP files; Android publishes a tar.gz SDK and APK; macOS publishes a
universal (arm64 + x86_64) tar.gz SDK, consumer-tested after extraction, and
an unsigned `.dmg` holding `Vector War.app`, validated mounted; Linux publishes
the GUI as a tarball and the SDK in these formats:

| Format | Install shape | Validation |
| --- | --- | --- |
| DEB | `/usr` SDK for Debian-family systems | Extract, run C11/C++98 consumers for every linkage, ABI audit |
| RPM | `/usr` SDK for RPM-family systems | Extract, run C11/C++98 consumers for every linkage, ABI audit |
| tar.gz | Prefix-local raw SDK | Extract, run C11/C++98 consumers for every linkage, ABI audit |

[`package_linux_sdk.py`](../../scripts/ci/package_linux_sdk.py) creates and
validates all three formats from one installed SDK. The combined package is
named `ggpo-sdk` and replaces the 0.3.0 `ggpo-sdk-shared` / `ggpo-sdk-static`
packages. Single-flavor builds still produce those older names. All artifacts and the combined `SHA256SUMS` file are attached to
the GitHub Release. When GitHub gives the macOS package jobs no runner, or
the owner cancels them by hand, the other platforms publish without them and
the release text says what is missing (since 1.1.0; see
[Releases without macOS packages](CIWorkflows.md#releases-without-macos-packages)).

The Linux SDK is built in
[`docker/linux-release/Dockerfile`](../../docker/linux-release/Dockerfile)
(Ubuntu 22.04), so it needs glibc 2.35 or newer: Ubuntu 22.04, Debian 12,
Linux Mint 21, SteamOS and newer.
[`audit_linux_sdk.py --max-glibc 2.35`](../../scripts/ci/audit_linux_sdk.py)
fails the release if `libGGPO.so`, or a consumer program linked against
`libGGPO.a`, requires a newer `GLIBC_` symbol. The CI lanes keep building on
[`docker/linux/Dockerfile`](../../docker/linux/Dockerfile) (Ubuntu 24.04)
with the audit's default ceiling, 2.39. The Linux Vector War GUI tarball is
built in that 24.04 image too, so it needs glibc 2.39; only the SDK has the
2.35 floor.

## Platform status

| Platform | Current build status | Main blockers |
| --- | --- | --- |
| Windows | Supported SDK and Vector War build | Existing reference platform |
| Linux | SDK and SDL2 Vector War GUI supported through the Ubuntu 24.04 container; the release SDK is built on Ubuntu 22.04 (glibc 2.35 and newer) | Additional distribution formats remain follow-up work |
| Android | NDK SDK and SDL2/touch Vector War APK for arm64-v8a, armeabi-v7a, and x86_64 | Physical-device qualification remains follow-up work |
| macOS | Universal SDK (arm64 + x86_64) and SDL2 Vector War app built for macOS 11, tested in CI on macOS 15 and 26, released as a tar.gz SDK and an unsigned `.dmg`; plays generic and Vector War E2E pairs against Linux, Windows, Android and itself, and is the public game's fourth player | — |
| Other mobile platforms and consoles | No build target | Platform services, lifecycle, socket policy, packaging, and validation absent |

The build-port roadmap should preserve the public API while moving OS facilities
behind explicit adapters. See [Portability](Portability.md).
