# GGPO Developer Guide

The GGPO Network Library Developer Guide is for developers who are integrating the GGPO Network Library into their applications.

> **Versions:** GGPO NEXT 1.0.0 is the last version that keeps parity with
> the original GGPO. From 1.1.0 on, behavior and the ABI can change; see
> [Compatibility with the original GGPO](../README.md#compatibility-with-the-original-ggpo)
> and each release's notes.

## Contents

- [Platform overview](#platform-overview)
- [Install the SDK](#install-the-sdk)
  - [Windows with MSVC](#windows-with-msvc)
    - [MSVC: release SDK](#msvc-release-sdk)
    - [MSVC: build from source](#msvc-build-from-source)
    - [MSVC: dynamic linking](#msvc-dynamic-linking)
    - [MSVC: static linking](#msvc-static-linking)
    - [MSVC: deploy](#msvc-deploy)
  - [Windows with MinGW-w64](#windows-with-mingw-w64)
    - [MinGW: release SDK](#mingw-release-sdk)
    - [MinGW: build from source](#mingw-build-from-source)
    - [MinGW: dynamic linking](#mingw-dynamic-linking)
    - [MinGW: static linking](#mingw-static-linking)
    - [MinGW: cross-compile from Linux](#mingw-cross-compile-from-linux)
    - [MinGW: deploy](#mingw-deploy)
  - [Linux](#linux)
    - [Linux: DEB or RPM package](#linux-deb-or-rpm-package)
    - [Linux: raw SDK (`tar.gz`)](#linux-raw-sdk-targz)
    - [Linux: build from source](#linux-build-from-source)
    - [Linux: dynamic linking](#linux-dynamic-linking)
    - [Linux: static linking](#linux-static-linking)
    - [Linux: deploy](#linux-deploy)
  - [Android](#android)
    - [Android: release SDK](#android-release-sdk)
    - [Android: build from source](#android-build-from-source)
    - [Android: dynamic linking](#android-dynamic-linking)
    - [Android: static linking](#android-static-linking)
    - [Android: deploy](#android-deploy)
  - [macOS](#macos)
    - [macOS: release SDK](#macos-release-sdk)
    - [macOS: build from source](#macos-build-from-source)
    - [macOS: dynamic linking](#macos-dynamic-linking)
    - [macOS: static linking](#macos-static-linking)
    - [macOS: deploy](#macos-deploy)
- [Common to all platforms](#common-to-all-platforms)
  - [SDK contents](#sdk-contents)
  - [Link GGPO into an application](#link-ggpo-into-an-application)
    - [Static versus dynamic on each platform](#static-versus-dynamic-on-each-platform)
  - [Linking without CMake](#linking-without-cmake)
  - [Build options](#build-options)
  - [Add GGPO to another CMake project](#add-ggpo-to-another-cmake-project)
  - [Floating-point determinism](#floating-point-determinism)
  - [Deployment and license](#deployment-and-license)
  - [Run the standalone Vector War sample](#run-the-standalone-vector-war-sample)
  - [Play Vector War over the Internet](#play-vector-war-over-the-internet)
  - [Upgrading from 1.0.0](#upgrading-from-100)
  - [Upgrading from 0.3.0](#upgrading-from-030)
- [Game State and Inputs](#game-state-and-inputs)
- [Using State and Inputs for Synchronization](#using-state-and-inputs-for-synchronization)
- [Programming guide](#programming-guide)
  - [Create a session](#create-a-session)
  - [Register players](#register-players)
  - [Implement state callbacks](#implement-state-callbacks)
  - [Run one frame](#run-one-frame)
  - [Report diagnostics](#report-diagnostics)
  - [Send application messages](#send-application-messages)
- [Tuning Your Application: Frame Delay vs. Speculative Execution](#tuning-your-application-frame-delay-vs-speculative-execution)
- [Sample Application](#sample-application)
- [Best Practices and Troubleshooting](#best-practices-and-troubleshooting)
  - [Isolate Game State from Non-Game State](#isolate-game-state-from-non-game-state)
  - [Define a Fixed Time Quanta for Advancing Your Game State](#define-a-fixed-time-quanta-for-advancing-your-game-state)
  - [Separate Updating Game State from Rendering in Your Game Loop](#separate-updating-game-state-from-rendering-in-your-game-loop)
  - [Make Sure Your Game State Advances Deterministically](#make-sure-your-game-state-advances-deterministically)
    - [Beware of Random Number Generators](#beware-of-random-number-generators)
    - [Beware of External Time Sources (aka. Wall clock time)](#beware-of-external-time-sources-aka-wall-clock-time)
  - [Beware of Dangling References](#beware-of-dangling-references)
  - [Beware of Static Variables or Other Hidden State](#beware-of-static-variables-or-other-hidden-state)
  - [Use the GGPO SyncTest Feature.  A Lot.](#use-the-ggpo-synctest-feature--a-lot)
- [Where to Go from Here](#where-to-go-from-here)

## Platform overview

Everything above the platform layer is the same code, API and wire format on
every platform. Only the small OS adapter behind `platform.h`, the toolchain,
and the packaged files differ. Peers on any two platforms can play each other.

```mermaid
flowchart TB
    subgraph COMMON["Common to all platforms"]
        direction TB
        APP["Your game<br/>deterministic simulation<br/>save / load / advance<br/>callbacks"]
        API["Public C API<br/>ggponet.h<br/>same header, API and ABI"]
        CORE["GGPO core, portable C++<br/>P2P, spectator, SyncTest<br/>sync and rollback<br/>input queues, time sync"]
        NET["UDP protocol<br/>same wire format"]
        PKG["CMake package<br/>GGPO::GGPO<br/>GGPO::shared<br/>GGPO::static"]
        APP --> API --> CORE --> NET
        PKG -.-> APP
    end

        PLAT["platform.h<br/>OS adapter interface<br/>time, waits,<br/>UDP sockets,<br/>config, log paths"]
    NET --> PLAT
    CORE --> PLAT

    subgraph WIN["Windows adapter<br/>platform_windows.cpp"]
        direction TB
        MSVC["MSVC<br/>GGPO.dll, GGPO.lib<br/>libGGPO.lib<br/>/MD runtime"]
        MINGW["MinGW-w64<br/>libGGPO.dll<br/>libGGPO.dll.a<br/>libGGPO.a<br/>MSVCRT runtime"]
    end

    subgraph POSIX["POSIX adapter<br/>platform_posix.cpp"]
        direction TB
        LINUX["Linux x86_64<br/>libGGPO.so.1<br/>libGGPO.a<br/>DEB, RPM, tar.gz"]
        ANDROID["Android NDK<br/>API 21+<br/>libGGPO.so, libGGPO.a<br/>arm64-v8a<br/>armeabi-v7a<br/>x86_64"]
        MACOS["macOS 11+<br/>universal<br/>arm64 + x86_64<br/>libGGPO.dylib<br/>libGGPO.a"]
    end

    PLAT --> WIN
    PLAT --> POSIX
```

The [platform sections](#install-the-sdk) cover each box at the bottom; the
[common sections](#common-to-all-platforms) cover the box at the top. Internal
structure is described in the [architecture docs](architecture/README.md).

## Install the SDK

GGPO supports five platforms. Each has its own section below, with one
subsection per option: use a release SDK, build from source, link dynamically,
link statically, and deploy. What applies to every platform (CMake usage, build
options, floating point, Vector War) follows in
[Common to all platforms](#common-to-all-platforms).

| Platform | Release download |
| --- | --- |
| [Windows with MSVC](#windows-with-msvc) (Visual Studio 2022+; clang-cl with the DLL) | `ggpo-1.1.0-windows-x64.zip`, `ggpo-1.1.0-windows-x86.zip` |
| [Windows with MinGW-w64](#windows-with-mingw-w64) (MSYS2, cross compilers) | `ggpo-1.1.0-windows-x64-mingw.zip`, `ggpo-1.1.0-windows-x86-mingw.zip` |
| [Linux](#linux) (x86_64, GCC or Clang) | `ggpo-1.1.0-linux-x86_64.deb` / `.rpm` / `.tar.gz` |
| [Android](#android) (arm64-v8a, armeabi-v7a, x86_64; API 21+) | `ggpo-1.1.0-android.tar.gz` |
| [macOS](#macos) (universal arm64 + x86_64; macOS 11+) | `ggpo-1.1.0-macos-universal.tar.gz` |

Downloads are on [GGPO Next Releases](https://github.com/irregularthanis/ggpo-next/releases).
Windows is supported in both 64-bit (`x64`/x86-64) and 32-bit (`x86`/Win32)
forms, with separate SDKs for MSVC and MinGW-w64.

### Windows with MSVC

For Visual Studio applications, and clang-cl applications that link the DLL.
The static library links with the MSVC linker from Visual Studio 2022
(toolset v143) or newer. Since 1.1.0 it is compiled without `/GL`
(link-time code generation), so it no longer needs the exact toolset version
that built the release.

#### MSVC: release SDK

Download `ggpo-1.1.0-windows-x64.zip` (64-bit) or `ggpo-1.1.0-windows-x86.zip` (32-bit), verify it
with `Get-FileHash -Algorithm SHA256` against `SHA256SUMS`, and extract it to
its own folder such as `C:/ggpo-sdk`:

```text
C:/ggpo-sdk/
├── include/ggponet.h
├── bin/GGPO.dll                  # shared library (runtime)
├── lib/GGPO.lib                  # import library for GGPO.dll
├── lib/libGGPO.lib               # static library
├── lib/*.pdb                     # debug symbols
├── lib/cmake/GGPO/
└── share/GGPO/
```

Release SDKs are Release builds using the dynamic C runtime (`/MD`). Never
extract one into the same folder as a MinGW SDK: both contain
`lib/cmake/GGPO/`. `find_package(GGPO)` rejects a MinGW SDK in an MSVC project
with a message naming the right download.

#### MSVC: build from source

Install Visual Studio 2022 with the Desktop development with C++ workload,
CMake, and Python 3. From a Developer PowerShell prompt in the source checkout:

```powershell
cmake -S . -B build -G "Visual Studio 17 2022" -A x64 `
  -DGGPO_BUILD_SDK=ON `
  -DGGPO_BUILD_VECTORWAR=ON
cmake --build build --config Release --parallel
cmake --install build --config Release --prefix C:/ggpo-sdk
```

Change `-A x64` to `-A Win32` for a 32-bit SDK. The install contains both
`GGPO.dll` (with its `GGPO.lib` import library) and `libGGPO.lib`. Use
`--config Debug` for a Debug SDK, installed into its own prefix (such as
`C:/ggpo-sdk-debug`): Debug and Release files have the same names, so
installing both into one prefix overwrites the first. Since 1.1.0 the C
runtime follows `CMAKE_MSVC_RUNTIME_LIBRARY`: add
`-DCMAKE_MSVC_RUNTIME_LIBRARY=MultiThreaded` for a `/MT` static library
(1.0.0 always used `/MD` in Release). See [build options](#build-options) for
single-flavor and test-free builds.

#### MSVC: dynamic linking

Link `lib/GGPO.lib` and define `GGPO_SHARED_LIB`. `GGPO.dll` works with Debug
and Release applications alike.

```powershell
# CMake
cmake -S . -B build -DCMAKE_PREFIX_PATH=C:/ggpo-sdk
cmake --build build --config Release --parallel
```

```bat
:: Without CMake
cl /MD /I C:\ggpo-sdk\include /DGGPO_SHARED_LIB main.cpp /link /LIBPATH:C:\ggpo-sdk\lib GGPO.lib
```

#### MSVC: static linking

Link `lib/libGGPO.lib` plus `ws2_32.lib` and `winmm.lib`, and do **not** define
`GGPO_SHARED_LIB`.

```powershell
# CMake
cmake -S . -B build -DCMAKE_PREFIX_PATH=C:/ggpo-sdk -DGGPO_USE_STATIC=ON
cmake --build build --config Release --parallel
```

```bat
:: Without CMake
cl /MD /I C:\ggpo-sdk\include main.cpp /link /LIBPATH:C:\ggpo-sdk\lib libGGPO.lib ws2_32.lib winmm.lib
```

The release `libGGPO.lib` links only into `/MD` applications (Release,
RelWithDebInfo). MSVC rejects it in a Debug (`/MDd`) or `/MT` build with a
runtime-library mismatch (`LNK2038`). For a Debug static build, link the DLL in
Debug configurations or [build GGPO from source](#msvc-build-from-source) with
`--config Debug`; for `/MT`, build it from source with
`-DCMAKE_MSVC_RUNTIME_LIBRARY=MultiThreaded` (since 1.1.0).

#### MSVC: deploy

- **Dynamic:** copy `bin/GGPO.dll` next to `application_x.exe`. For
  development, adding the SDK's `bin` directory to `PATH` is enough.
- **Static:** no GGPO file. Ship the usual VC++ redistributable for `/MD`.

### Windows with MinGW-w64

For GCC-based MinGW-w64 applications: MSYS2 shells, standalone toolchains, and
`x86_64-w64-mingw32` / `i686-w64-mingw32` cross compilers on Linux.

#### MinGW: release SDK

Download `ggpo-1.1.0-windows-x64-mingw.zip` (64-bit) or `ggpo-1.1.0-windows-x86-mingw.zip` (32-bit)
and extract it to its own folder, such as `C:/ggpo-sdk-mingw`
(`/c/ggpo-sdk-mingw` in MSYS2). It contains `bin/libGGPO.dll`, the import
library `lib/libGGPO.dll.a`, the static `lib/libGGPO.a`, and
`share/GGPO/TOOLCHAIN.txt`, which names the toolchain that built it. Never
merge it with an MSVC SDK: MinGW's linker also searches `.lib` names, and
`find_package(GGPO)` rejects an MSVC SDK in a MinGW project.

Both SDKs use the MSVCRT C runtime: x64 is built in MSYS2 `MINGW64` and x86 in
`MINGW32`, matching existing MinGW projects such as FBNeo. Whether your
toolchain can use them:

| Toolchain | Dynamic `libGGPO.dll` | Static x64 `libGGPO.a` | Static x86 `libGGPO.a` |
| --- | --- | --- | --- |
| MSYS2 `MINGW64` / `MINGW32`, current GCC | Yes | **Tested** | **Tested** |
| Other GCC builds with the same runtime and exception model (matching WinLibs or MinGW-builds flavors, distribution cross compilers), same or newer GCC | Yes | Expected to work, untested | Expected to work, untested |
| x86 toolchains using SJLJ exceptions (some older MinGW-builds) | Yes | — | **Not supported:** link errors |
| UCRT toolchains (MSYS2 `UCRT64`, llvm-mingw `*-ucrt`) | Yes | **Not supported** | **Not supported** |
| Clang-based MinGW (llvm-mingw, MSYS2 `CLANG64`), libc++ | Yes | **Not supported** | **Not supported** |
| GCC older than the SDK's | Yes | May fail to link | May fail to link |

The reasons are under [static linking](#mingw-static-linking). If your
toolchain cannot use the static library, link the DLL or
[build from source](#mingw-build-from-source).

#### MinGW: build from source

From an MSYS2 `MINGW64` shell (x64) or `MINGW32` shell (x86), matching the
release SDKs. Any MSYS2 environment, including `UCRT64`, works for a build that
your own project then links; the static library then matches by construction.

```bash
pacman -S --needed mingw-w64-x86_64-{gcc,cmake,ninja,python}   # MINGW32: mingw-w64-i686-*, UCRT64: mingw-w64-ucrt-x86_64-*
cmake -S . -B build/mingw -G Ninja -DCMAKE_BUILD_TYPE=Release \
  -DCMAKE_INSTALL_PREFIX="$PWD/build/ggpo-sdk-mingw"
cmake --build build/mingw --parallel
cmake --install build/mingw
```

To build from Linux, add `-DCMAKE_TOOLCHAIN_FILE=mingw-w64-x86_64.cmake` from
[cross-compiling](#mingw-cross-compile-from-linux). Tests need Windows (or
Wine) to run, so add `-DBUILD_TESTING=OFF` when only producing the SDK. Vector
War is not built with MinGW.

#### MinGW: dynamic linking

Link `lib/libGGPO.dll.a` and define `GGPO_SHARED_LIB`. `libGGPO.dll` works with
**every** MinGW toolchain of the same architecture, including `UCRT64`,
`CLANG64` and llvm-mingw: it embeds the MinGW C/C++ runtime and exposes only C.

```bash
# CMake (MSYS2)
cmake -S . -B build -G Ninja -DCMAKE_BUILD_TYPE=Release -DCMAKE_PREFIX_PATH=/c/ggpo-sdk-mingw
cmake --build build --parallel

# Without CMake
g++ -DGGPO_SHARED_LIB -I/c/ggpo-sdk-mingw/include main.cpp -L/c/ggpo-sdk-mingw/lib -lGGPO
```

A MinGW program can also use the **MSVC** SDK's `GGPO.dll`, linked directly
without CMake, because GGPO's interface is plain C:

```bash
gcc -DGGPO_SHARED_LIB -I/c/ggpo-sdk/include main.c /c/ggpo-sdk/bin/GGPO.dll
```

#### MinGW: static linking

Link `lib/libGGPO.a` plus `-lws2_32 -lwinmm`, and do **not** define
`GGPO_SHARED_LIB`.

```bash
# CMake (MSYS2)
cmake -S . -B build -G Ninja -DCMAKE_BUILD_TYPE=Release -DCMAKE_PREFIX_PATH=/c/ggpo-sdk-mingw \
  -DGGPO_USE_STATIC=ON
cmake --build build --parallel

# Without CMake
g++ -I/c/ggpo-sdk-mingw/include main.cpp /c/ggpo-sdk-mingw/lib/libGGPO.a -lws2_32 -lwinmm -static
```

`libGGPO.a` is C++ code linked against the application's own runtime, so the
application's toolchain must match the SDK's in three ways
([compatibility table](#mingw-release-sdk)):

1. **C runtime:** MSVCRT.
2. **Exception model:** SEH for x64, DWARF-2 for x86 (MSYS2's defaults). Check
   with `g++ -v`: `--enable-sjlj-exceptions`, or `--disable-dw2-exceptions` on
   i686, rules it out.
3. **GCC version:** the same or newer than the GCC in `TOOLCHAIN.txt`; an older
   GCC can fail with missing `libstdc++` symbols.

The MSVC SDK's static `libGGPO.lib` cannot be used from MinGW.

**Fully static executables.** Linking `libGGPO.a` puts GGPO inside the
executable, but GCC still links its own runtime dynamically by default. The
`.exe` then needs `libstdc++-6.dll`, `libgcc_s_seh-1.dll` (x64) or
`libgcc_s_dw2-1.dll` (x86), and `libwinpthread-1.dll` at run time. The `-static`
flag in the command above links them in too; with CMake add:

```cmake
if(MINGW)
    target_link_options(application_x PRIVATE -static)
endif()
```

`-static-libgcc -static-libstdc++` alone is not enough when `libwinpthread` is
a DLL in your toolchain. Check the result with
`objdump -p application_x.exe | grep "DLL Name"`: only Windows system DLLs
(`KERNEL32.dll`, `msvcrt.dll`, `WS2_32.dll`, `WINMM.dll`, ...) should remain.

#### MinGW: cross-compile from Linux

Extract the MinGW SDK on the Linux host and use a toolchain file such as:

```cmake
# mingw-w64-x86_64.cmake  (use i686-w64-mingw32 for 32-bit)
set(CMAKE_SYSTEM_NAME Windows)
set(CMAKE_SYSTEM_PROCESSOR x86_64)
set(CMAKE_C_COMPILER   x86_64-w64-mingw32-gcc)
set(CMAKE_CXX_COMPILER x86_64-w64-mingw32-g++)
set(CMAKE_RC_COMPILER  x86_64-w64-mingw32-windres)
set(CMAKE_FIND_ROOT_PATH /usr/x86_64-w64-mingw32 $ENV{HOME}/ggpo-sdk-mingw)
set(CMAKE_FIND_ROOT_PATH_MODE_PROGRAM NEVER)
set(CMAKE_FIND_ROOT_PATH_MODE_LIBRARY ONLY)
set(CMAKE_FIND_ROOT_PATH_MODE_INCLUDE ONLY)
set(CMAKE_FIND_ROOT_PATH_MODE_PACKAGE ONLY)
```

```bash
# Dynamic; add -DGGPO_USE_STATIC=ON for static
cmake -S . -B build -G Ninja -DCMAKE_TOOLCHAIN_FILE=mingw-w64-x86_64.cmake \
  -DCMAKE_BUILD_TYPE=Release -DCMAKE_PREFIX_PATH=$HOME/ggpo-sdk-mingw

# Without CMake: dynamic, then static
x86_64-w64-mingw32-g++ -DGGPO_SHARED_LIB -I$HOME/ggpo-sdk-mingw/include main.cpp -L$HOME/ggpo-sdk-mingw/lib -lGGPO
x86_64-w64-mingw32-g++ -I$HOME/ggpo-sdk-mingw/include main.cpp $HOME/ggpo-sdk-mingw/lib/libGGPO.a -lws2_32 -lwinmm -static
```

With `CMAKE_FIND_ROOT_PATH_MODE_PACKAGE ONLY`, which most cross toolchain files
set, `find_package` searches only below `CMAKE_FIND_ROOT_PATH`. Add the SDK
directory there, as above, or `find_package(GGPO)` will not find it.

Distribution cross compilers (Debian/Ubuntu `g++-mingw-w64`, Fedora
`mingw64-gcc-c++`) use MSVCRT and work with the dynamic SDK. For the static
SDK, check them as described under [static linking](#mingw-static-linking) or
build GGPO from source with the same cross compiler.

#### MinGW: deploy

- **Dynamic:** copy `bin/libGGPO.dll` next to `application_x.exe` (or
  `GGPO.dll` when using the MSVC DLL). It needs no MinGW runtime DLLs.
- **Static:** no GGPO file. Ship your toolchain's runtime DLLs unless the
  executable is fully static (see [static linking](#mingw-static-linking)).

### Linux

For x86_64 applications built with GCC or Clang. `GGPO_SHARED_LIB` is not used.
The release packages need glibc 2.35 or newer (Ubuntu 22.04, Debian 12,
Linux Mint 21, SteamOS and newer): they are built on Ubuntu 22.04, and the
release job fails if the library or a program linked against `libGGPO.a`
requires a newer `GLIBC_` symbol.

#### Linux: DEB or RPM package

```bash
# Debian or Ubuntu
sudo apt install ./ggpo-1.1.0-linux-x86_64.deb
# Fedora or another RPM-family system
sudo dnf install ./ggpo-1.1.0-linux-x86_64.rpm
```

The package is named `ggpo-sdk` and installs under `/usr`: the public header in
`/usr/include`, `libGGPO.so*`, `libGGPO.a` and the CMake metadata in `/usr/lib`
(`/usr/lib64` for the RPM), and license/readme files in `/usr/share/GGPO`. Ordinary
`find_package(GGPO CONFIG REQUIRED)` finds it without an additional prefix.
Upgrading from 0.3.0 replaces whichever of `ggpo-sdk-shared` or
`ggpo-sdk-static` is installed.

#### Linux: raw SDK (`tar.gz`)

Use the raw archive for an unprivileged, application-local, or CI installation:

```bash
sha256sum --check SHA256SUMS --ignore-missing
tar -xzf ggpo-1.1.0-linux-x86_64.tar.gz
```

```text
ggpo-1.1.0-linux-x86_64/
├── include/ggponet.h
├── lib/libGGPO.so -> libGGPO.so.1
├── lib/libGGPO.so.1 -> libGGPO.so.1.1.0
├── lib/libGGPO.so.1.1.0
├── lib/libGGPO.a
├── lib/cmake/GGPO/
└── share/GGPO/
    ├── LICENSE
    └── README.md
```

All Linux formats contain the same files; the format only controls how the SDK
is installed.

#### Linux: build from source

Install Docker, then run the same Ubuntu 24.04 image used by Linux CI:

```bash
python3 scripts/linux/build_in_container.py \
  --compiler gcc --packages --out build/linux-gcc
```

This builds, tests and installs both libraries into `build/linux-gcc/install`;
verified DEB, RPM, and raw artifacts are written to `build/linux-gcc/packages`.
Select `clang` with `--compiler clang`. `--library shared` or `--library static`
builds a single flavor instead.

This image is Ubuntu 24.04, so these packages need glibc 2.39. To build
packages that match the release (glibc 2.35 and newer), use the release image
and ceiling (GCC only; that image has no Clang):

```bash
python3 scripts/linux/build_in_container.py \
  --compiler gcc --packages --out build/linux-release \
  --dockerfile docker/linux-release/Dockerfile --image ggpo-linux-release:local \
  --max-glibc 2.35
```

Give the release image its own `--image` tag, as above; otherwise it replaces
the default `ggpo-linux-ci:local` image.

Run the extended sanitizer qualification with the same image:

```bash
python3 scripts/linux/build_in_container.py \
  --compiler clang --library static --sanitizers \
  --out build/linux-sanitizers
```

This instruments production GGPO objects, all registered tests, and the
installed C11/C++98 consumers with ASan and UBSan. Sanitizer runs use the static
library only.

#### Linux: dynamic linking

Link `lib/libGGPO.so`. For a DEB/RPM install, omit `CMAKE_PREFIX_PATH` and the
`-I`/`-L` paths.

```bash
# CMake
cmake -S . -B build -DCMAKE_BUILD_TYPE=Release -DCMAKE_PREFIX_PATH=$HOME/ggpo-1.1.0-linux-x86_64
cmake --build build --parallel

# Without CMake
g++ -I$HOME/ggpo-1.1.0-linux-x86_64/include main.cpp \
  -L$HOME/ggpo-1.1.0-linux-x86_64/lib -lGGPO -Wl,-rpath,'$ORIGIN'
```

#### Linux: static linking

Link `lib/libGGPO.a`.

```bash
# CMake
cmake -S . -B build -DCMAKE_BUILD_TYPE=Release -DCMAKE_PREFIX_PATH=$HOME/ggpo-1.1.0-linux-x86_64 \
  -DGGPO_USE_STATIC=ON
cmake --build build --parallel

# Without CMake
g++ -I$HOME/ggpo-1.1.0-linux-x86_64/include main.cpp $HOME/ggpo-1.1.0-linux-x86_64/lib/libGGPO.a
```

#### Linux: deploy

- **Dynamic:** DEB and RPM installs need nothing extra (since 1.1.0 the RPM
  installs into `/usr/lib64`, which Fedora and other lib64 systems search;
  the DEB and the tarball use `lib`). Otherwise ship
  `libGGPO.so.1` with the application and set an application-relative RPATH:

  ```cmake
  set_target_properties(application_x PROPERTIES
      INSTALL_RPATH "$ORIGIN/../lib")
  ```

  During development, `LD_LIBRARY_PATH=$HOME/ggpo-1.1.0-linux-x86_64/lib ./application_x`
  also works.
- **Static:** no GGPO file.

### Android

For NDK applications on arm64-v8a, armeabi-v7a, and x86_64, API 21 or newer.
`GGPO_SHARED_LIB` is not used.

| Dimension | Supported variants | Qualification |
| --- | --- | --- |
| CPU ABI | `arm64-v8a` (64-bit ARM), `armeabi-v7a` (32-bit ARM), `x86_64` (64-bit x86) | All three build, run the shared test suite, pass SDK audits, and ship in the Android SDK and Vector War APK |
| Android version | API 21+ (Android 5.0 and newer) | API 21 is the binary/API floor; full emulator and APK smoke tests run on API 21 and API 35 |
| Build type | Release; Debug qualification on `arm64-v8a` | Release is packaged for all ABIs; CI also exercises one Debug build |
| NDK | Release SDK: the pinned NDK r27 LTS, recorded in the archive's `TOOLCHAIN.txt`; compatibility CI: the current NDK exposed by `ANDROID_NDK_LATEST_HOME` | The release job builds installed consumers for every ABI with r27; CI records `source.properties`; NDKs older than r27 are not a compatibility guarantee |

API level and NDK revision are different dimensions. API 21 means the produced
library can target older Android systems; it does **not** mean CI builds with an
older NDK. The Gradle APK build ([`build.gradle`](../src/apps/vectorwar/android/app/build.gradle))
reads the selected NDK's exact revision from its `source.properties` and uses
that same installation for native compilation. The APK currently compiles and
targets API 35 while retaining `minSdk 21`.

#### Android: release SDK

`ggpo-1.1.0-android.tar.gz` contains one complete CMake prefix per ABI:

```text
ggpo-1.1.0-android/
├── LICENSE
├── TOOLCHAIN.txt
├── arm64-v8a/{include,lib,share}/
├── armeabi-v7a/{include,lib,share}/
└── x86_64/{include,lib,share}/
```

`TOOLCHAIN.txt` records the NDK the archive was built with (r27 LTS). Build
against it with NDK r27 or newer.

Always select the directory matching the application's `ANDROID_ABI`. In a
Gradle `externalNativeBuild`, pass
`-DGGPO_DIR=/path/to/ggpo-1.1.0-android/${ANDROID_ABI}/lib/cmake/GGPO` so each
ABI finds its own prefix. The NDK toolchain re-roots package searches, so
`CMAKE_PREFIX_PATH` alone does not find the SDK.

#### Android: build from source

Install Android Studio or the command-line SDK with the NDK, CMake, and Ninja.
Build one ABI at a time; API 21 is the supported floor:

```bash
cmake -S . -B build/android -G Ninja \
  -DCMAKE_TOOLCHAIN_FILE="$ANDROID_NDK_HOME/build/cmake/android.toolchain.cmake" \
  -DANDROID_ABI=arm64-v8a -DANDROID_PLATFORM=21 \
  -DANDROID_SUPPORT_FLEXIBLE_PAGE_SIZES=ON \
  -DCMAKE_BUILD_TYPE=Release -DGGPO_BUILD_VECTORWAR=OFF \
  -DBUILD_TESTING=OFF -DCMAKE_INSTALL_PREFIX="$PWD/build/android-install"
cmake --build build/android --parallel
cmake --install build/android
```

`ANDROID_SUPPORT_FLEXIBLE_PAGE_SIZES=ON` keeps the 16 KB page alignment that
the release libraries have; NDK r27 links with 4 KB alignment without it, and
r28 or newer aligns to 16 KB by default.
Use `armeabi-v7a` or `x86_64` for the other release ABIs. Normal repository CI
also builds and runs the Android test suite; `BUILD_TESTING=OFF` above is only
for an application SDK build without a connected device.

#### Android: dynamic linking

Link `lib/libGGPO.so` from the ABI's prefix.

```bash
# CMake
cmake -S . -B build -G Ninja \
  -DCMAKE_TOOLCHAIN_FILE=$ANDROID_NDK_HOME/build/cmake/android.toolchain.cmake \
  -DANDROID_ABI=arm64-v8a -DANDROID_PLATFORM=21 \
  -DGGPO_DIR=$HOME/ggpo-1.1.0-android/arm64-v8a/lib/cmake/GGPO

# Without CMake ($triple = aarch64-linux-android21, etc.; $abi = arm64-v8a, etc.)
$triple-clang++ -I$HOME/ggpo-1.1.0-android/$abi/include main.cpp \
  -L$HOME/ggpo-1.1.0-android/$abi/lib -lGGPO
```

#### Android: static linking

Link `lib/libGGPO.a` from the ABI's prefix.

```bash
# CMake: the dynamic command plus
  -DGGPO_USE_STATIC=ON

# Without CMake
$triple-clang++ -I$HOME/ggpo-1.1.0-android/$abi/include main.cpp \
  $HOME/ggpo-1.1.0-android/$abi/lib/libGGPO.a
```

#### Android: deploy

- **Dynamic:** package the matching ABI's unversioned `libGGPO.so` under the
  APK's `lib/<abi>/` directory; Gradle does this for linked native libraries.
- **Static:** no separate GGPO file; GGPO is linked into the application's
  native library.

### macOS

For macOS applications on Apple Silicon and Intel, macOS 11 Big Sur or newer.
`GGPO_SHARED_LIB` is not used.

| Dimension | Supported variants | Qualification |
| --- | --- | --- |
| Architecture | One universal binary: `arm64` and `x86_64` | Both slices ship in every library; CI runs the tests natively on both |
| macOS version | macOS 11+ | Built for 11.0; calling a newer API without an availability check fails the build, and every slice is audited for minimum macOS 11.0. Tests run on macOS 15 and 26; GitHub offers no older runners, so 11–14 are not run |
| Toolchain | Xcode 16.4 (Apple Clang), pinned in CI | Any Xcode that still accepts an 11.0 deployment target can build from source |

The SDK is unsigned. A library needs no notarization: the application that
embeds it signs it along with everything else in its bundle.

#### macOS: release SDK

`ggpo-1.1.0-macos-universal.tar.gz` is one CMake prefix:

```text
ggpo-1.1.0-macos-universal/
├── include/ggponet.h
├── lib/libGGPO.a, libGGPO.1.1.0.dylib (+ libGGPO.1.dylib, libGGPO.dylib links)
├── lib/cmake/GGPO/
├── share/GGPO/  (LICENSE, README.md)
└── LICENSE
```

Pass `-DCMAKE_PREFIX_PATH=/path/to/ggpo-1.1.0-macos-universal` to the
application's configure. The archive's libraries are universal, so an
application can build for either architecture or both.

#### macOS: build from source

Install Xcode or the Command Line Tools, and CMake:

```bash
cmake -S . -B build/macos -DCMAKE_BUILD_TYPE=Release \
  -DCMAKE_OSX_ARCHITECTURES="arm64;x86_64" \
  -DGGPO_BUILD_VECTORWAR=OFF -DCMAKE_INSTALL_PREFIX="$PWD/build/macos-install"
cmake --build build/macos --parallel
cmake --install build/macos
```

The deployment target defaults to 11.0. The default build also runs the test
suite; add `-DGGPO_RUN_TESTS_ON_BUILD=OFF` to skip it.

#### macOS: dynamic linking

Link `lib/libGGPO.dylib`. Its install name is `@rpath/libGGPO.1.dylib`, so the
application needs an rpath entry that points at wherever it ships the library.

```bash
# CMake
cmake -S . -B build -DCMAKE_OSX_ARCHITECTURES="arm64;x86_64" \
  -DCMAKE_OSX_DEPLOYMENT_TARGET=11.0 \
  -DCMAKE_PREFIX_PATH=$HOME/ggpo-1.1.0-macos-universal

# Without CMake
clang++ -arch arm64 -arch x86_64 -mmacosx-version-min=11.0 \
  -I$SDK/include main.cpp -L$SDK/lib -lGGPO -Wl,-rpath,@executable_path
```

#### macOS: static linking

Link `lib/libGGPO.a`.

```bash
# CMake: the dynamic command plus
  -DGGPO_USE_STATIC=ON

# Without CMake
clang++ -arch arm64 -arch x86_64 -mmacosx-version-min=11.0 \
  -I$SDK/include main.cpp $SDK/lib/libGGPO.a
```

#### macOS: deploy

- **Dynamic:** copy `libGGPO.1.dylib` into the app bundle's
  `Contents/Frameworks/` and link with
  `-Wl,-rpath,@executable_path/../Frameworks` (CMake: `INSTALL_RPATH`). For a
  plain command-line tool, put it next to the executable and use
  `@executable_path`.
- **Static:** no separate GGPO file; GGPO is linked into the executable.

## Common to all platforms

Everything in this section applies to every platform above.

### SDK contents

- Every SDK is an installed CMake package: `include/ggponet.h`,
  `lib/cmake/GGPO/`, `share/GGPO/` (license and readme), and **both** a shared
  and a static library.
- The public header, API, ABI and wire format are the same on every platform,
  so peers on different platforms can play each other as long as the game
  itself is deterministic across them (see
  [floating-point determinism](#floating-point-determinism)).
- Every release lists checksums in `SHA256SUMS`; verify a download before
  extracting it.
- Install each SDK in its own directory. Never merge two SDKs (for example MSVC
  and MinGW, or two Android ABIs) into one prefix.

### Link GGPO into an application

The application picks one flavor per executable and links only that one:

| | Dynamic (shared) | Static |
| --- | --- | --- |
| What you ship | The application **and** the GGPO runtime library | The application only (MinGW: see [static linking](#mingw-static-linking)) |
| Updating GGPO | Replace the runtime library (same major version) | Relink the application |
| Good for | Several programs sharing one GGPO; any MinGW environment | One self-contained binary; no runtime version mismatch |

For an application named `application_x`:

```cpp
#include <ggponet.h>

int main()
{
    GGPOSession *session = 0;
    (void)session;
    return 0;
}
```

The application's `CMakeLists.txt` is the same on every platform:

```cmake
cmake_minimum_required(VERSION 3.10)
project(application_x LANGUAGES CXX)

find_package(GGPO CONFIG REQUIRED)
add_executable(application_x main.cpp)
target_link_libraries(application_x PRIVATE GGPO::GGPO)
```

- Point CMake at the SDK with `-DCMAKE_PREFIX_PATH=<sdk directory>` (not needed
  for Linux DEB/RPM installs).
- `GGPO::GGPO` is the **shared** library by default. Configure with
  `-DGGPO_USE_STATIC=ON` to link the static library instead, or name the
  flavor in the project:

  ```cmake
  find_package(GGPO CONFIG REQUIRED COMPONENTS static)
  target_link_libraries(application_x PRIVATE GGPO::static)   # or GGPO::shared
  ```

- The targets carry the include directory, any system libraries, and
  `GGPO_SHARED_LIB` when it is needed. Link one flavor per executable, not both.

#### Static versus dynamic on each platform

One example per supported platform, building `main.cpp` without CMake. With
CMake, the static column is the dynamic configure command plus
`-DGGPO_USE_STATIC=ON`; each platform's linking subsections have both.

| Platform | Dynamic | Static |
| --- | --- | --- |
| [Windows, MSVC](#msvc-dynamic-linking) | `cl /MD /I C:\ggpo-sdk\include /DGGPO_SHARED_LIB main.cpp /link /LIBPATH:C:\ggpo-sdk\lib GGPO.lib` | `cl /MD /I C:\ggpo-sdk\include main.cpp /link /LIBPATH:C:\ggpo-sdk\lib libGGPO.lib ws2_32.lib winmm.lib` |
| [Windows, MinGW-w64](#mingw-dynamic-linking) | `g++ -DGGPO_SHARED_LIB -I/c/ggpo-sdk-mingw/include main.cpp -L/c/ggpo-sdk-mingw/lib -lGGPO` | `g++ -I/c/ggpo-sdk-mingw/include main.cpp /c/ggpo-sdk-mingw/lib/libGGPO.a -lws2_32 -lwinmm -static` |
| [Linux](#linux-dynamic-linking) | `g++ -I$SDK/include main.cpp -L$SDK/lib -lGGPO -Wl,-rpath,'$ORIGIN'` | `g++ -I$SDK/include main.cpp $SDK/lib/libGGPO.a` |
| [macOS](#macos-dynamic-linking) (universal) | `clang++ -arch arm64 -arch x86_64 -I$SDK/include main.cpp -L$SDK/lib -lGGPO -Wl,-rpath,@executable_path` | `clang++ -arch arm64 -arch x86_64 -I$SDK/include main.cpp $SDK/lib/libGGPO.a` |
| [Android](#android-dynamic-linking) (arm64-v8a) | `aarch64-linux-android21-clang++ -I$SDK/arm64-v8a/include main.cpp -L$SDK/arm64-v8a/lib -lGGPO` | `aarch64-linux-android21-clang++ -I$SDK/arm64-v8a/include main.cpp $SDK/arm64-v8a/lib/libGGPO.a` |

`$SDK` is the extracted SDK directory. What changes between the columns is the
same everywhere: the library file, and on Windows `GGPO_SHARED_LIB` plus the
system libraries (`ws2_32`, `winmm`) that the static library needs.

### Linking without CMake

The platform sections give exact compiler commands. They follow the same rules:

- Add `<sdk>/include` to the include path and link either the shared library
  or the static library file, never both.
- On Windows, define `GGPO_SHARED_LIB` for the shared library only; the static
  library must **not** define it. Other platforms ignore it.
- With GNU-style linkers, list libraries **after** the sources: they resolve
  left to right.
- GGPO is C++. A C application that links the static library must do its final
  link with the C++ driver (`g++`, `clang++`) or add `-lstdc++`. CMake does
  this automatically when the application's `project()` enables `CXX`
  (`project(app C CXX)`); a `C`-only project fails to link.

### Build options

These apply to every source build, whatever the platform:

| Option | Effect |
| --- | --- |
| *(default)* | Build both the shared and the static library |
| `-DBUILD_SHARED_LIBS=ON` / `OFF` | Build only the shared / only the static library |
| `-DGGPO_BUILD_SHARED=OFF`, `-DGGPO_BUILD_STATIC=OFF` | Turn off one flavor individually |
| `-DGGPO_BUILD_VECTORWAR=OFF` | Skip Vector War (always off for MinGW) |
| `-DGGPO_BUILD_VECTORWAR_GUI=OFF` | Build only the portable Vector War core and headless fixture, without SDL or Win32 frontends |
| `-DGGPO_RUN_TESTS_ON_BUILD=OFF` | Build tests but run them explicitly with `ctest` |
| `-DBUILD_TESTING=OFF` | Consumer or packaging-only build, no tests |
| `-DGGPO_BUILD_SDK=OFF` | Build Vector War against an installed SDK found through `CMAKE_PREFIX_PATH` or `GGPO_DIR` (since 1.1.0; it failed to configure before) |
| `-DCMAKE_MSVC_RUNTIME_LIBRARY=MultiThreaded` | MSVC: build with `/MT` instead of `/MD` (since 1.1.0) |
| `-DGGPO_INSTALL_LIBDIR=lib64` | Library directory under the install prefix (default `lib`; the RPM uses `lib64`) |

Since 1.1.0, changing `BUILD_SHARED_LIBS` in an existing build directory
(setting, flipping or removing it with `-UBUILD_SHARED_LIBS`) resets both
flavor options, even one passed in the same configure; set `GGPO_BUILD_SHARED`
or `GGPO_BUILD_STATIC` in a later configure to change it. Before, the first
configure's choice stayed. On ELF and
Mach-O systems the shared library exports only the `ggpo_*` functions, and
`libGGPO.a` is position-independent, so it also links into a shared library.

### Add GGPO to another CMake project

A project can build GGPO from source as part of its own build:

```cmake
add_subdirectory(third_party/ggpo-next)
target_link_libraries(application_x PRIVATE GGPO::GGPO)
```

Since 1.1.0 an embedded GGPO builds the library alone. It leaves the parent's
`CMAKE_BUILD_TYPE`, `CMAKE_CONFIGURATION_TYPES`, install prefix, CTest and
CPack settings as they are, builds neither its tests nor Vector War, adds no
install rules and does not run its test suite during the parent's build. Pass
`-DGGPO_BUILD_TESTS=ON` (with `BUILD_TESTING`), `-DGGPO_BUILD_VECTORWAR=ON` or
`-DGGPO_INSTALL=ON` to opt back in. The targets are `GGPO::GGPO` (shared
when built, otherwise static), `GGPO::shared` and `GGPO::static`; the original
GGPO's plain `GGPO` target name is not provided. Set `BUILD_SHARED_LIBS`
before `add_subdirectory` to build one flavor. GGPO's output directories are
the parent's too: with `CMAKE_RUNTIME_OUTPUT_DIRECTORY` and the others set, a
shared GGPO lands next to the parent's programs (since the fifth audit pass;
before, GGPO's own Debug and Release directories replaced them, and on Windows
the program did not find `GGPO.dll`). A parent that sets none keeps GGPO's own
(`bin/<arch>/<Config>` and `lib/<arch>/<Config>` in GGPO's build directory,
for every configuration),
so GGPO's tests and Vector War, when turned on, find a shared `GGPO.dll` next
to them.

### Floating-point determinism

GGPO only keeps peers in sync if every peer's game simulation computes
bit-identical results. GGPO's own builds force consistent floating point where
a platform's default differs, and a game playing across platforms should use
the same flags for its simulation code:

| Platform | Flag used by GGPO | Why |
| --- | --- | --- |
| 32-bit MinGW | `-msse2 -mfpmath=sse` | GCC's x87 default rounds differently from MSVC, x64 and Linux |
| Android | `-ffp-contract=off` | Clang fuses multiply-add (FMA) on ARM, changing results |
| macOS | `-ffp-contract=off` | Apple Clang fuses multiply-add on Apple Silicon, as on Android |

### Deployment and license

- **Dynamic:** ship GGPO's runtime library where the platform loader finds it
  (see each platform's deploy subsection).
- **Static:** no GGPO file at run time.
- GGPO is MIT licensed, so either flavor may be distributed in closed-source
  applications; include the license text from `share/GGPO/LICENSE` either way.

### Run the standalone Vector War sample

Release pages also attach Vector War builds, independent of the SDK linkage:

| Platform | Archive | Run |
| --- | --- | --- |
| Windows x64 / x86 | `ggpo-1.1.0-vectorwar-windows-x64.zip`, `ggpo-1.1.0-vectorwar-windows-x86.zip` (Win32/GDI; needs the Microsoft Visual C++ 2015–2022 Redistributable for the same architecture) | `VectorWar.exe`, same arguments as Linux |
| Linux x86_64, glibc 2.39+ (Ubuntu 24.04 or newer) | `ggpo-1.1.0-vectorwar-linux-x86_64.tar.gz` (SDL2) | See below |
| Android, all ABIs | `ggpo-1.1.0-vectorwar-android.apk` (SDL2; a debug-signed, debuggable build) | `adb install ggpo-1.1.0-vectorwar-android.apk` |
| macOS 11+, Apple Silicon and Intel | `ggpo-1.1.0-vectorwar-macos.dmg` (SDL2) | See below |

The Linux sample is built on Ubuntu 24.04, so unlike the SDK (glibc 2.35) it
does not run on Ubuntu 22.04, Debian 12 or Linux Mint 21.

On Linux, install the SDL2 runtime, extract the archive, and launch two local
players in separate terminals:

```bash
sudo apt install libsdl2-2.0-0
./vectorwar 7000 2 local 127.0.0.1:7001
./vectorwar 7001 2 127.0.0.1:7000 local
```

On macOS, open the `.dmg` and drag Vector War to Applications. The app is
unsigned, so macOS blocks the first launch. On macOS 15 and later, double-click
it, dismiss the warning, then click **Open Anyway** next to Vector War in
System Settings → Privacy & Security. On macOS 11–14, right-click it, choose
Open, then Open again in the dialog. Later launches work normally. When macOS
asks whether Vector War may accept incoming network
connections, allow it for direct or hole-punched play; relay play works
either way. Launched from Finder it shows the start screen; for the command
line, run the executable inside the bundle:

```bash
"/Applications/Vector War.app/Contents/MacOS/VectorWar" 7000 2 local 127.0.0.1:7001
```

Arrow keys steer, `D` fires, function keys disconnect players, and Escape
exits; `S` (and the touch bomb button) sends a bomb input that the game does
not use. The Android launcher accepts the same local port, player count, and
peer endpoints; touch controls map to the same steering and fire inputs.
Vector War is not built with MinGW. The Windows and Linux archives include the
license and the detailed [Vector War architecture guide](architecture/VectorWar.md);
the `.dmg` includes the license only, and the APK neither.

To build the APK from source, install JDK 17, Gradle and the Android SDK with
an NDK, extract the [SDL2 2.30.9 source](https://github.com/libsdl-org/SDL/releases/tag/release-2.30.9),
and point the build at it (the release job does the same):

```bash
gradle -p src/apps/vectorwar/android assembleDebug \
  -PsdlDir=/path/to/SDL2-2.30.9 [-PmatchmakingHost=HOST[:PORT]]
```

`SDL2_SOURCE_DIR` in the environment works instead of `-PsdlDir`; the APK is
written to `src/apps/vectorwar/android/app/build/outputs/apk/debug/`.

### Play Vector War over the Internet

Vector War supports direct `IP:PORT` play and matchmade Internet play. Run the
GUI without arguments and choose **Matchmaking**, then enter the same server,
player count (2–4), and optional lobby code on every device. Release downloads
already fill in the public server; a source build leaves it empty unless
built with `GGPO_VECTORWAR_MATCHMAKING_HOST`. The server places
players in the lobby, starts every peer pair on its relay, and the clients then
try an authenticated direct UDP path while keeping the relay available.

The equivalent desktop command is:

```text
VectorWar --matchmaking HOST[:PORT] PLAYERS [LOBBY] LOCAL_PORT [--relay-only]
```

- `HOST` is the matchmaking server; the default UDP port is `7100`.
- `PLAYERS` is `2`, `3`, or `4`.
- `LOBBY` is an optional shared code of up to eight letters or digits.
- `LOCAL_PORT` is the public UDP port; use `0` to choose one automatically.
- `--relay-only` disables direct-path negotiation for diagnosis or comparison.

The in-game legend reports each peer's platform and active path. On Windows,
press `P` to open the performance monitor, which also reports the active route,
active RTT, and relay RTT per remote player. A match can contain both direct
and relayed pairs, and a failed direct route falls back to the relay without
changing GGPO's session.

Operators can deploy or remove the reference server with the manual
[`Deploy matchmaking server`](../.github/workflows/deploy-matchmaking.yml)
workflow or follow the [Terraform instructions](../infra/terraform/README.md).
After an automatic `master` deployment, CI resolves the DuckDNS name and runs
one required four-player game across Linux, Windows/MSVC, Android and macOS through the OCI
relay. The standalone
[`Public multi-platform game`](../.github/workflows/public-multiplatform-game.yml)
workflow defaults to optional mode and reports a neutral skip before building
when no server is deployed; select required mode when absence must fail.
Applications integrating GGPO do not inherit this service automatically: it is
Vector War sample infrastructure, implemented outside GGPO's API and protocol.
See [Matchmaking, relay and hole punching](architecture/Matchmaking.md) for the
packet flow, compatibility rules, security boundaries, and tests.

### Upgrading from 1.0.0

1.1.0 is the first release that departs from the original GGPO (see
[Compatibility with the original GGPO](../README.md#compatibility-with-the-original-ggpo)).
Nothing declared in `ggponet.h` was removed: existing code compiles unchanged, and the Windows
compatibility gate runs executables built against the original library with
the new one. The wire format is unchanged apart from one opt-in message type,
so 1.0.0 and 1.1.0 peers can play together.

| Change | What to do |
| --- | --- |
| SyncTest no longer writes `synclogs/` files by default | Call [`ggpo_set_synctest_logging`](architecture/API.md#ggpo_set_synctest_logging) if you diff those logs |
| SyncTest results are available through the API | Optionally check [`ggpo_get_synctest_result`](architecture/API.md#ggpo_get_synctest_result) in automated runs |
| Closing a session notifies the other players at once | Nothing; they get `GGPO_EVENTCODE_DISCONNECTED_FROM_PEER` within a round trip instead of after the timeout |
| Raising the frame delay mid-session works | Nothing; 1.0.0 could stop in an assertion or desync |
| A player disconnected before any of their input arrived no longer stops the others | Nothing; 1.0.0 stopped the remaining players in an assertion in `sync.cpp` when the player left, timed out or was removed with `ggpo_disconnect_player` |
| A failed UDP receive no longer stops the receive loop; Windows ignores ICMP "port unreachable" | Nothing |
| A failed assertion exits with status 1 (`EXIT_FAILURE`); 1.0.0 exited with 0 | Treat a non-zero exit as a crash in launchers and scripts; nothing to change in the game |
| On Linux, macOS and Android, assertions and SyncTest mismatches always write their `stderr` line, even when the [diagnostic handler](#report-diagnostics) returns non-zero; it now skips only the Windows message box | Nothing; filter `GGPO assertion failed:` lines if your logs collect stderr |
| New: `env ggpo.debugger.wait=1` stops a Linux, macOS or Android process for a debugger after an assertion | Optional, for debugging |
| New: a [diagnostic handler](#report-diagnostics) | Optional |
| New: [application messages](#send-application-messages) | Optional; enable them only for players on 1.1.0 or newer |
| The Linux, macOS and Android shared libraries no longer export the C++-mangled `ggpo_client_chat`, a no-op that `ggponet.h` never declared (Windows never exported it) | Nothing, unless you declared it yourself; drop the call |
| Inputs that do not fit GGPO's 18-byte input buffer are rejected: `ggpo_start_session` with `input_size` above 18, `ggpo_start_synctest` / `ggpo_start_spectating` with `input_size × num_players` above 18, and a spectator in such a P2P session, return `GGPO_ERRORCODE_INVALID_REQUEST` | Nothing for inputs that fit; 1.0.0 failed an assertion or overran memory instead |
| More bad arguments are rejected with `GGPO_ERRORCODE_INVALID_REQUEST`: a `num_players` outside 1 to `GGPO_MAX_PLAYERS` in any `ggpo_start_*`, a SyncTest `frames` outside 1 to 9, a null or wrong-size buffer in `ggpo_add_local_input` (P2P) and `ggpo_synchronize_input`, a null buffer in a SyncTest `ggpo_add_local_input`, and a negative `ggpo_set_frame_delay` | Nothing for valid calls; 1.0.0 failed an assertion, read past a buffer or misplaced inputs instead |
| `ggpo_set_frame_delay` returns `GGPO_ERRORCODE_INVALID_REQUEST` for a delay above the session's maximum, `GGPO_DEFAULT_MAX_FRAME_DELAY` (30) unless [`ggpo_set_max_frame_delay`](architecture/API.md#ggpo_set_max_frame_delay) raises it to at most `GGPO_MAX_FRAME_DELAY` (60), and `GGPO_ERRORCODE_INVALID_PLAYER_HANDLE` for a remote player or a slot not added yet | For a delay above 30, call `ggpo_set_max_frame_delay` first; peers need not agree on it. 1.0.0 accepted any delay and any handle, and a large delay or a remote handle later failed an assertion |
| Corrupt or crafted `Input` packets are dropped, and a spectator that stops acknowledging is disconnected (see [Networking](architecture/Networking.md#input-delivery-and-acknowledgement)) | Nothing; 1.0.0 failed an assertion or wrote past its input buffer |
| Input from a peer whose first frame is above `GGPO_MAX_FRAME_DELAY` (60), whose input size differs from the session's, or that arrives before the endpoint synchronized, is dropped; long runs of frames travel over several packets instead of one | Nothing for peers on a delay of 60 or less; 1.0.0 failed an assertion on such input, or once the unacknowledged frames changed more than 4096 bits (three frames in which all 18 input bytes change) |
| A P2P host takes `GGPO_MAX_SPECTATORS` (32) spectators | Nothing; 1.0.0 failed an assertion at the 14th spectator of a two-player session |
| Spectators learn that the host left: closing the host session tells them, and a spectator session times out after 5000 ms (notice at 750 ms) | Handle `GGPO_EVENTCODE_DISCONNECTED_FROM_PEER` in spectator sessions; 1.0.0 never sent it there |
| The disconnect timers survive the 32-bit millisecond clock wrap (49.7 days of uptime on Windows); a notify start at or past the timeout sends no `GGPO_EVENTCODE_CONNECTION_INTERRUPTED` | Nothing |
| SyncTest counts a frame whose number and checksum both differ once, and saving a frame whose `save_game_state` fails without a buffer no longer crashes it | Nothing; loading such a frame still ends the process, as in 1.0.0, so a SyncTest whose saves fail stops at the first rollback to one |
| The static library on Windows has no `DllMain`, so it links into a DLL that defines one; `GGPO.dll` keeps it | Nothing |
| With SyncTest logging on, `ggpo_log` lines go to the frame's `synclogs/` files | Nothing; diff them as the [SyncTest section](#use-the-ggpo-synctest-feature--a-lot) describes |
| A single-config CMake build (Ninja, Makefiles) without `CMAKE_BUILD_TYPE` is Release; building GGPO from source needs CMake 3.13 (the `cmake --install` commands in this guide need 3.15) | Pass `-DCMAKE_BUILD_TYPE=Debug` for an unoptimized build |
| MSVC builds take the C runtime from `CMAKE_MSVC_RUNTIME_LIBRARY` (default `/MD`, as before) and drop `/GL` and `/GS-`, so `libGGPO.lib` links with any Visual Studio 2022 or newer toolset and keeps stack cookies | Nothing for `/MD` applications; a `/MT` application can now [build GGPO from source](#msvc-build-from-source) with `-DCMAKE_MSVC_RUNTIME_LIBRARY=MultiThreaded` |
| On Linux, Android and macOS the shared library exports only the `ggpo_*` functions; 1.0.0 also exported about 290 internal C++ symbols, such as `Log` and `UdpProtocol` methods | Nothing, unless you called GGPO's internal functions through the shared library; they were never part of the API |
| `libGGPO.a` is position-independent, so it links into a shared library or plugin | Nothing |
| The RPM installs into `/usr/lib64`, where Fedora and other lib64 systems find it; 1.0.0's `/usr/lib` copy was not found at run time | Drop any `LD_LIBRARY_PATH` or `ld.so.conf` workaround |
| The MinGW SDK archives are flat, like the MSVC ones: `bin/`, `include/`, `lib/` and `share/` at the top | If you used the folder inside the 1.0.0 archive (such as `C:/ggpo-sdk-mingw/ggpo-1.1.0-windows-x64-mingw`), use the extraction folder itself |
| A project that adds GGPO with `add_subdirectory` gets the library alone: no change to its build type, configuration types, install prefix, CTest or CPack, no GGPO tests, Vector War or install rules (see [Add GGPO to another CMake project](#add-ggpo-to-another-cmake-project)) | Link `GGPO::GGPO`; opt in with `GGPO_BUILD_TESTS`, `GGPO_BUILD_VECTORWAR` or `GGPO_INSTALL` if you relied on them |
| `-DGGPO_BUILD_SDK=OFF` builds Vector War against an installed SDK; 1.0.0 failed to configure | Optional |
| Changing `BUILD_SHARED_LIBS` in an existing build directory resets the flavor options | Nothing; 1.0.0 kept the first configure's flavors |
| Linux packages are labelled with the build machine's architecture | Nothing for the x86_64 release packages |
| The installed `share/GGPO/README.md` links to this release's files on GitHub | Nothing |
| The Linux packages need glibc 2.35 or newer (1.0.0 needed 2.38), and the DEB declares the glibc it needs (`libc6 (>= 2.35)` for the release), so apt refuses an older system instead of installing a library that cannot load | Nothing; more systems are supported |
| The Android SDK is built with NDK r27 LTS and records it in `TOOLCHAIN.txt` | Build with NDK r27 or newer |

### Upgrading from 0.3.0

| 0.3.0 download | 0.4.0 download |
| --- | --- |
| `windows-x64-shared.zip` / `windows-x64-static.zip` | `windows-x64.zip` |
| `windows-x86-shared.zip` / `windows-x86-static.zip` | `windows-x86.zip` |
| `linux-x86_64-shared.{deb,rpm,tar.gz}` / `linux-x86_64-static.{deb,rpm,tar.gz}` | `linux-x86_64.{deb,rpm,tar.gz}` |

Projects that linked `GGPO::GGPO` against a **static** 0.3.0 SDK should add
`-DGGPO_USE_STATIC=ON`, because the combined SDK defaults to shared.
`GGPOTargets.cmake` is now split into `GGPOSharedTargets.cmake` and
`GGPOStaticTargets.cmake`; include `GGPOConfig.cmake` (via `find_package`)
rather than either file directly.

See the [build architecture](architecture/Build.md#install-layout) for the
canonical layout and the [release workflow](architecture/Build.md#release-packages)
for its validation and publication contract.

## Game State and Inputs

Your game probably has many moving parts.  GGPO only depends on these two: 

- **Game State** describes the current state of everything in your game.  In a shooter, this would include the position of the ship and all the enemies on the screen, the location of all the bullets, how much health each opponent has, the current score, etc. etc. 

- **Game Inputs** are the set of things which modify the game state.  These obviously include the joystick and button presses done by the player, but can include other non-obvious inputs as well.  For example, if your game uses the current time of day to calculate something in the game, the current time of day at the beginning of a frame is also an input.

There are many other things in your game engine that are neither game state nor inputs.  For example, your audio and video renderers are not game state since they don't have an effect on the outcome of the game.  If you have a special effects engine that's generating effects that do not have an impact on the game, they can be excluded from the game state as well.

## Using State and Inputs for Synchronization

**Upgrade from 1.0.0 (unreleased change).** Older releases exposed the native spectator
path during setup. Applications can now listen to confirmed frames on one peer and let
viewers join an application-owned stream later. Existing clients need no changes.
Compile against a matching header and library when opting in.

```cpp
// Immediately after ggpo_start_session, before adding players.
#ifdef GGPO_HAS_CONFIRMED_INPUT_CALLBACK
if (ggpo_set_confirmed_input_callback(session, on_confirmed, &history) != GGPO_OK)
    return false;
#endif
```

The [two-peer example](../tests/smoke/confirmed_input.cpp) copies a fixed-size input
record in the callback and advances viewers after polling. A confirmed input may
precede its simulated frame when delay is enabled. Publish a snapshot only after
simulation through its last confirmed input, then start replay at the next frame.
Use a portable state format and version each stream. If a reader falls behind the
bounded history, give it a fresh snapshot. Keep network I/O and compression off the
polling path. See the [callback contract](architecture/API.md#ggpo_set_confirmed_input_callback).
This unreleased extension on the 1.1.0 base accepts 1–18 bytes per player, up to
72 composite bytes for four players. The first draft limited a player to 9 bytes.
The callback remains setup-only and introduces no additional GGPO messages.

Each player in a GGPO networked game has a complete copy of your game running.  GGPO needs to keep both copies of the game state in sync to ensure that both players are experiencing the same game.  It would be much too expensive to send an entire copy of the game state between players every frame.  Instead GGPO sends the players' inputs to each other and has each player step the game forward.  In order for this to work, your game engine must meet three criteria:

- The game simulation must be fully deterministic.  That is, for any given game state and inputs, advancing the game state by exactly 1 frame must result in identical game states for all players.
- The game state must be fully encapsulated and serializable.  
- Your game engine must be able to load, save, and execute a single simulation frame without rendering the result of that frame.  This will be used to implement rollbacks.

## Programming guide

GGPO coordinates rollback by calling the application through
`GGPOSessionCallbacks`. The public declarations are in
[`ggponet.h`](../src/include/ggponet.h); [Vector War](architecture/VectorWar.md)
is the complete reference integration.

### Create a session

`GGPOSession` is opaque, so applications hold a pointer. Populate every callback
before starting the session:

```cpp
GGPOSession *ggpo = 0;
GGPOSessionCallbacks cb = { 0 };

cb.begin_game      = game_begin;
cb.save_game_state = game_save;
cb.load_game_state = game_load;
cb.log_game_state  = game_log;
cb.free_buffer     = game_free;
cb.advance_frame   = game_advance_rollback_frame;
cb.on_event        = game_on_event;

GGPOErrorCode result = ggpo_start_session(
    &ggpo, &cb, "my_game", 2, sizeof(GameInput), 7000);
if (!GGPO_SUCCEEDED(result)) {
    /* Report the error and do not use ggpo. */
}
```

The application name is diagnostic metadata. The final argument is the local
UDP port; remote endpoints are registered separately. A session represents one
match. Close it with `ggpo_close_session(ggpo)` before replacing it.

### Register players

Call `ggpo_add_player()` exactly once per player. `player_num` is one-based and
must be within the session's declared player count.

```cpp
GGPOPlayer local = { 0 };
local.size = sizeof(local);
local.type = GGPO_PLAYERTYPE_LOCAL;
local.player_num = 1;

GGPOPlayer remote = { 0 };
remote.size = sizeof(remote);
remote.type = GGPO_PLAYERTYPE_REMOTE;
remote.player_num = 2;
strcpy(remote.u.remote.ip_address, "192.168.0.100");
remote.u.remote.port = 7001;

GGPOPlayerHandle local_handle;
GGPOPlayerHandle remote_handle;
result = ggpo_add_player(ggpo, &local, &local_handle);
if (GGPO_SUCCEEDED(result)) {
    result = ggpo_add_player(ggpo, &remote, &remote_handle);
}
```

Keep the local handle: `ggpo_add_local_input()` requires it. Event callbacks
use the returned handles to identify peers.

### Implement state callbacks

The saved buffer must contain all deterministic simulation state and no
presentation-only state. The save callback owns the allocation until GGPO calls
`free_buffer`.

```cpp
GameState game_state;

bool GGPO_CALL game_save(unsigned char **buffer, int *len,
                         int *checksum, int)
{
    *len = sizeof(game_state);
    *buffer = (unsigned char *)malloc(*len);
    if (!*buffer) return false;
    memcpy(*buffer, &game_state, *len);
    *checksum = calculate_checksum(*buffer, *len);
    return true;
}

bool GGPO_CALL game_load(unsigned char *buffer, int len)
{
    if (len != sizeof(game_state)) return false;
    memcpy(&game_state, buffer, len);
    return true;
}

void GGPO_CALL game_free(void *buffer)
{
    free(buffer);
}
```

GGPO does not act on what `game_save` and `game_load` return (as in 1.0.0),
so a game whose load can fail should stop the session itself; see the
[API reference](architecture/API.md#load_game_state).

Also implement `log_game_state` for SyncTest diagnostics, `on_event` for
connection state, and the deprecated `begin_game` callback as a successful
no-op. The [API reference](architecture/API.md#required-callbacks) describes all
seven callback contracts.

### Run one frame

Submit each local player's current input, request the synchronized input array,
and advance only on success:

```cpp
GameInput local_input = read_local_input();
GameInput inputs[2] = { 0 };
int disconnect_flags = 0;

result = ggpo_add_local_input(
    ggpo, local_handle, &local_input, sizeof(local_input));
if (GGPO_SUCCEEDED(result)) {
    result = ggpo_synchronize_input(
        ggpo, inputs, sizeof(inputs), &disconnect_flags);
}
if (GGPO_SUCCEEDED(result)) {
    advance_deterministic_state(inputs, disconnect_flags);
    ggpo_advance_frame(ggpo);
    render_current_state();
}
ggpo_idle(ggpo, 0);
```

During rollback, `advance_frame` must call `ggpo_synchronize_input()`, advance
exactly one deterministic frame, and call `ggpo_advance_frame()`. It must not
sample devices, render, or emit presentation effects for replayed frames. The
[Vector War callbacks](../src/apps/vectorwar/vectorwar.cpp) provide the tested
reference flow.

### Report diagnostics

Since 1.1.0 a game can receive what GGPO would otherwise only log or show in
its own dialog: failed assertions, failed UDP sends and receives, and SyncTest
mismatches. Install one handler for the process, before starting sessions:

```cpp
static int GGPO_CALL on_ggpo_diagnostic(const GGPODiagnostic *d, void *user)
{
    game_log("ggpo: %s", d->message);   // message is valid only during the call
    return d->kind == GGPO_DIAGNOSTIC_SYNCTEST_MISMATCH;  // non-zero: no dialog
}

ggpo_set_diagnostic_handler(on_ggpo_diagnostic, NULL);
```

Returning non-zero skips the Windows message box for assertions and SyncTest
mismatches. On Linux, macOS and Android the default is a line on stderr,
which is written whatever the handler returns. A failed assertion still ends
the process afterwards, with exit status `EXIT_FAILURE` since 1.1.0 (it was
0). To debug an assertion on those platforms, run the game with
`env ggpo.debugger.wait=1`: the process stops after the stderr line, which
names the pid to attach `gdb -p` or `lldb -p` to (`SIGCONT` resumes it).
Network failures are rate-limited. The handler must not call back into a
session. See
[`ggpo_set_diagnostic_handler`](architecture/API.md#ggpo_set_diagnostic_handler).

### Send application messages

Since 1.1.0 a P2P session can carry small game-defined messages (chat, rematch
requests) alongside the inputs. They never enter the inputs or the saved
state, so they cannot cause a rollback or a desync, but delivery is not
guaranteed: resend what matters. Messages are off for each player until the
game enables them, and should be enabled only for players known to run 1.1.0
or newer, for example as agreed in your lobby. Older GGPO builds drop the
message, and some end the process on it.

```cpp
// After ggpo_add_player, for each remote player that supports messages:
ggpo_enable_app_messages(ggpo, remote_handle, 1);

// Send to one player, or GGPO_INVALID_HANDLE for every enabled player:
ggpo_send_app_message(ggpo, GGPO_INVALID_HANDLE,
                      CHAT_CHANNEL, 0, text, (int)strlen(text));

// After ggpo_idle, drain what arrived:
GGPOPlayerHandle from;
int channel, tag, len;
unsigned char data[GGPO_MAX_APP_MESSAGE_BYTES];
while (ggpo_poll_app_message(ggpo, &from, &channel, &tag, data, &len)) {
    handle_message(from, channel, tag, data, len);
}
```

A message carries at most `GGPO_MAX_APP_MESSAGE_BYTES` (640) bytes; `channel`
and `tag` are yours to define. Each player keeps the newest 16 waiting
messages. See [Application messages](architecture/API.md#application-messages)
for every return code.

## Tuning Your Application: Frame Delay vs. Speculative Execution

GGPO uses both frame delay and speculative execution to hide latency.  It does so by allowing the application developer the choice of how many frames that they'd like to delay input by.  If it takes more time to transmit a packet than the number of frames specified by the game, GGPO will use speculative execution to hide the remaining latency.  This number can be tuned by the application mid-game if you so desire (raising it mid-game needs GGPO NEXT 1.1.0 or newer; earlier versions, like the original GGPO, could stop in an assertion or desync).  Since 1.1.0 the delay is at most `GGPO_DEFAULT_MAX_FRAME_DELAY` (30) frames, unless `ggpo_set_max_frame_delay` raises that limit to as much as `GGPO_MAX_FRAME_DELAY` (60).  Choosing a proper value for the frame delay depends very much on your game.  Here are some helpful hints.

In general you should try to make your frame delay as high as possible without affecting the qualitative experience of the game.  For example, a fighting game requires pixel perfect accuracy, excellent timing, and extremely tightly controlled joystick motions.  For this type of game, any frame delay larger than 1 can be noticed by most intermediate players, and expert players may even notice a single frame of delay.  On the other hand, board games or puzzle games which do not have very strict timing requirements may get away with setting the frame latency as high as 4 or 5 before users begin to notice.

Another reason to set the frame delay high is to eliminate the glitching that can occur during a rollback. The longer the rollback, the more likely the user is to notice the discontinuities caused by temporarily executing the incorrect prediction frames.  For example, suppose your game has a feature where the entire screen will flash for exactly 2 frames immediately after the user presses a button.  Suppose further that you've chosen a value of 1 for the frame latency and the time to transmit a packet is 4 frames.  In this case, a rollback is likely to be around 3 frames (4 – 1 = 3).  If the flash occurs on the first frame of the rollback, your 2-second flash will be entirely consumed by the rollback, and the remote player will never get to see it!  In this case, you're better off either specifying a higher frame latency value or redesigning your video renderer to delay the flash until after the rollback occurs.

## Sample Application

Vector War, in [`src/apps/vectorwar`](../src/apps/vectorwar), is a small game
that uses GGPO to keep 2 to 4 players in sync on Windows, Linux, Android and
macOS. Downloads, the start screen, matchmaking and the command line are in
[Run the standalone Vector War sample](#run-the-standalone-vector-war-sample)
and [Play Vector War over the Internet](#play-vector-war-over-the-internet);
how it integrates GGPO is walked through in
[Vector War](architecture/VectorWar.md).

## Best Practices and Troubleshooting

Below is a list of recommended best practices you should consider while porting your application to GGPO.  Many of these recommendations are easy to follow even if you're not starting a game from scratch.  Most applications will already conform to most of the recommendations below.

### Isolate Game State from Non-Game State

GGPO will periodically request that you save and load the entire state of your game.  For most games the state that needs to be saved is a tiny fraction of the entire game.  Usually the video and audio renderers, look up tables, textures, sound data and your code segments are either constant from frame to frame or not involved in the calculation of game state.  These do not need to be saved or restored.

You should isolate non-game state from the game state as much as possible.  For example, you may consider encapsulating all your game state into a single C structure.  This both clearly delineates what is game state and was is not and makes it trivial to implement the save and load callbacks (see the Reference Guide for more information).

### Define a Fixed Time Quanta for Advancing Your Game State

GGPO will occasionally need to rollback and single-step your application frame by frame.  This is difficult to do if your game state advances by a variable tick rate.  You should try to make your game state advanced by a fixed time quanta per frame, even if your render loop does not.

### Separate Updating Game State from Rendering in Your Game Loop

GGPO will call your advance frame callback many times during a rollback.  Any effects or sounds which are genearted during the rollback need to be deferred until after the rollback is finished.  This is most easily accomplished by separating your game state from your render state.  When you're finished, your game loop may look something like this:

```
   Bool finished = FALSE;
   GameState state;
   Inputs inputs;

   do {
      GetControllerInputs(&inputs);
      finished = AdvanceGameState(&inputs, &state);
      if (!finished) {
         RenderCurrentFrame(&gamestate);
      }
   while (!finished);
```

In other words, your game state should be determined solely by the inputs, your rendering code should be driven by the current game state, and you should have a way to easily advance the game state forward using a set of inputs without rendering.

### Make Sure Your Game State Advances Deterministically

Once you have your game state identified, make sure the next game state is computed solely from your game inputs.  This should happen naturally if you have correctly identified all the game state and inputs, but it can be tricky sometimes.  Here are some things which are easy to overlook:

#### Beware of Random Number Generators

Many games use random numbers in the computing of the next game state.  If you use one, you must ensure that they are fully deterministic, that the seed for the random number generator is same at frame 0 for both players, and that the state of the random number generator is included in your game state.  Doing both of these will ensure that the random numbers which get generated for a particular frame are always the same, regardless of how many times GGPO needs to rollback to that frame.

#### Beware of External Time Sources (aka. Wall clock time)

Be careful if you use the current time of day in your game state calculation.  This may be used for an effect on the game or to derive other game state (e.g. using the timer as a seed to the random number generator).  The time on two computers or game consoles is almost never in sync and using time in your game state calculations can lead to synchronization issues.  You should either eliminate the use of time in your game state or include the current time for one of the players as part of the input to a frame and always use that time in your calculations.

The use of external time sources in non-gamestate calculations is fine (e.g. computing the duration of effects on screen, or the attenuation of audio samples).

### Beware of Dangling References

If your game state contains any dynamically allocated memory be very careful in your save and load functions to rebase your pointers as you save and load your data.  One way to mitigate this is to use a base and offset to reference allocated memory instead of a pointer.  This can greatly reduce the number of pointers you need to rebase.

### Beware of Static Variables or Other Hidden State

The language your game is written in may have features which make it difficult to track down all your state.   Static automatic variables in C are an example of this behavior.  You need to track down all these locations and convert them to a form which can be saved.  For example, compare:

```
   // This will totally get you into trouble.
   int get_next_counter(void) {
      static int counter = 0; /* no way to roll this back... */
      counter++;
      return counter;
   }
```

To:
```
   // If you must, this is better
   static int global_counter = 0; /* move counter to a global */

   int get_next_counter(void) {
      global_counter++;
      return global_counter; /* use the global value */
   }

   /* the load_game_state callback, registered as cb.load_game_state */
   static bool GGPO_CALL
   game_load(unsigned char *buffer, int len)
   {
      ...
      global_counter = *((int *)buffer); /* restore it in load callback */
      ...
      return true;
   }
```

### Use the GGPO SyncTest Feature.  A Lot.

Once you've ported your application to GGPO, you can use the `ggpo_start_synctest` function to help track down synchronization issues which may be the result of leaky game state.  

The sync test session is a special, single player session which is designed to find errors in your simulation's determinism.  When running in a synctest session, GGPO will execute a 1 frame rollback for every frame of your game.  It compares the state of the frame when it was executed the first time to the state executed during the rollback, and raises an error if they differ.  If you used the `ggpo_log` function during your game's execution, you can diff the log of the initial frame vs the log of the rollback frame to track down errors (since 1.1.0; in 1.0.0 those lines never reached the files).

Since 1.1.0 those per-frame logs under `synclogs/` are off by default: call `ggpo_set_synctest_logging(session, 1)` after `ggpo_start_synctest` to write them. As in 1.0.0, a mismatch does not stop the session; since 1.1.0 it is also counted: `ggpo_get_synctest_result` returns how many frames differed and the first one, so an automated run can check it at the end, and a [diagnostic handler](#report-diagnostics) can replace the dialog for unattended runs.

By running synctest on developer systems continuously when writing game code, you can identify desync causing bugs immediately after they're introduced.

## Where to Go from Here

This document describes the most basic features of GGPO. To learn more:

- [Public API reference](architecture/API.md): every type, callback, function,
  event and error code in [`ggponet.h`](../src/include/ggponet.h), with a
  [minimal frame-loop example](architecture/API.md#minimal-frame-loop-example).
- [Architecture documentation](architecture/README.md): how the core, backends,
  networking and platform adapters fit together.
- [Vector War](architecture/VectorWar.md): the complete reference integration.

Good luck!
