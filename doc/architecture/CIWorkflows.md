# CI workflows

Every GitHub Actions workflow in [`.github/workflows`](../../.github/workflows),
what starts it, how its jobs depend on each other, and which check it reports.
The job graphs below mirror the graphs GitHub draws on each run's summary page:
boxes are jobs, **matrix** boxes expand into one job per entry, and arrows are
`needs:` dependencies. What each test proves is described in
[Testing](Testing.md); the cross-host matrix in detail in
[Native cross-platform qualification](CrossPlatformTesting.md).

## Contents

- [At a glance](#at-a-glance)
- [What starts what](#what-starts-what)
- [Change routing](#change-routing)
- [Required checks](#required-checks)
- [Platform compatibility workflows](#platform-compatibility-workflows)
  - [Linux compatibility](#linux-compatibility)
  - [Windows compatibility baseline](#windows-compatibility-baseline)
  - [MinGW compatibility](#mingw-compatibility)
  - [Android compatibility](#android-compatibility)
  - [macOS compatibility](#macos-compatibility)
- [Interoperability workflows](#interoperability-workflows)
  - [Native cross-platform E2E](#native-cross-platform-e2e)
  - [NAT traversal](#nat-traversal)
- [Server and deployment workflows](#server-and-deployment-workflows)
  - [Infrastructure](#infrastructure)
  - [Deploy matchmaking server](#deploy-matchmaking-server)
  - [Public multi-platform game](#public-multi-platform-game)
- [Release and scheduled workflows](#release-and-scheduled-workflows)
  - [Package release SDK](#package-release-sdk)
  - [Extended sanitizer qualification](#extended-sanitizer-qualification)
  - [macOS network diagnostics](#macos-network-diagnostics)
- [Policy workflows](#policy-workflows)
  - [Classify changes](#classify-changes)
  - [Owner approval](#owner-approval)
  - [Repository rules](#repository-rules)
- [Stacked pull requests](#stacked-pull-requests)
- [Master runs after a tested merge](#master-runs-after-a-tested-merge)
- [Missing macOS runners](#missing-macos-runners)
  - [Releases without macOS packages](#releases-without-macos-packages)
- [Runners, concurrency and cost](#runners-concurrency-and-cost)
- [Running a workflow by hand](#running-a-workflow-by-hand)

## At a glance

| Workflow (as shown in Actions) | File | Starts on | Required check |
| --- | --- | --- | --- |
| [Linux compatibility](#linux-compatibility) | [`linux-compatibility.yml`](../../.github/workflows/linux-compatibility.yml) | PR, push to `master`, manual | `Complete Linux compatibility` |
| [Windows compatibility baseline](#windows-compatibility-baseline) | [`windows-compatibility.yml`](../../.github/workflows/windows-compatibility.yml) | PR, push to `master`, manual | `Complete Windows compatibility` |
| [MinGW compatibility](#mingw-compatibility) | [`mingw-compatibility.yml`](../../.github/workflows/mingw-compatibility.yml) | PR, push to `master`, manual | `Complete MinGW compatibility` |
| [Android compatibility](#android-compatibility) | [`android-compatibility.yml`](../../.github/workflows/android-compatibility.yml) | PR, push to `master`, manual | `Complete Android compatibility` |
| [macOS compatibility](#macos-compatibility) | [`macos-compatibility.yml`](../../.github/workflows/macos-compatibility.yml) | PR, push to `master`, manual | `Complete macOS compatibility` |
| [Native cross-platform E2E](#native-cross-platform-e2e) | [`cross-platform-e2e.yml`](../../.github/workflows/cross-platform-e2e.yml) | PR, push to `master`, manual | `Complete native E2E matrix` |
| [NAT traversal](#nat-traversal) | [`nat-traversal.yml`](../../.github/workflows/nat-traversal.yml) | PR, push to `master`, Mondays 07:23 UTC, manual | `Complete NAT traversal checks` |
| [Infrastructure](#infrastructure) | [`infrastructure.yml`](../../.github/workflows/infrastructure.yml) | PR or push to `master` touching its paths, manual | — (`Complete infrastructure checks` reports, not required) |
| [Deploy matchmaking server](#deploy-matchmaking-server) | [`deploy-matchmaking.yml`](../../.github/workflows/deploy-matchmaking.yml) | Called by Infrastructure, manual | — |
| [Public multi-platform game](#public-multi-platform-game) | [`public-multiplatform-game.yml`](../../.github/workflows/public-multiplatform-game.yml) | Called by Infrastructure, manual | — |
| [Package release SDK](#package-release-sdk) | [`release-packages.yml`](../../.github/workflows/release-packages.yml) | Tag `v*`, manual (dry run) | — |
| [Extended sanitizer qualification](#extended-sanitizer-qualification) | [`sanitizer-qualification.yml`](../../.github/workflows/sanitizer-qualification.yml) | Mondays 06:17 UTC, manual | — |
| [macOS network diagnostics](#macos-network-diagnostics) | [`macos-network-diagnostics.yml`](../../.github/workflows/macos-network-diagnostics.yml) | Manual only | — |
| [Classify changes](#classify-changes) | [`classify-changes.yml`](../../.github/workflows/classify-changes.yml) | Called by the others only | — |
| [Owner approval](#owner-approval) | A repository ruleset, no workflow | Every PR to `master` | An approving review (the owner bypasses it) |
| [Repository rules](#repository-rules) | [`repository-rules.yml`](../../.github/workflows/repository-rules.yml) | PR, push to `master`, manual | — (`Repository rules` reports, not required) |

## What starts what

```mermaid
flowchart LR
    PR(["Pull request"])
    Push(["Push to master"])
    Tag(["Tag v*"])
    Cron(["Schedule<br/>(Mondays)"])
    Manual(["Manual<br/>Run workflow"])

    subgraph Gate["Per-change gate"]
        Linux["Linux<br/>compatibility"]
        Windows["Windows<br/>compatibility<br/>baseline"]
        MinGW["MinGW<br/>compatibility"]
        Android["Android<br/>compatibility"]
        MacOS["macOS<br/>compatibility"]
        E2E["Native<br/>cross-platform<br/>E2E"]
        NAT["NAT<br/>traversal"]
    end
    Rules["Repository<br/>rules"]
    Infra["Infrastructure"]
    Deploy["Deploy<br/>matchmaking<br/>server"]
    Game["Public<br/>multi-platform<br/>game"]
    Release["Package<br/>release SDK"]
    Sanitizers["Extended<br/>sanitizer<br/>qualification"]

    PR --> Gate
    Push --> Gate
    PR --> Rules
    Push --> Rules
    PR -->|"server, infra or<br/>workflow paths"| Infra
    Push -->|"server, infra, library<br/>or Vector War paths"| Infra
    Infra -->|"PR: plan"| Deploy
    Infra -->|"push: apply"| Deploy
    Infra -->|"after apply"| Game
    Tag --> Release
    Cron --> NAT
    Cron --> Sanitizers
    Manual -.-> Gate
    Manual -.-> Infra
    Manual -.-> Deploy
    Manual -.-> Game
    Manual -.-> Release
    Manual -.-> Sanitizers
```

## Change routing

Every per-change workflow first calls [Classify changes](#classify-changes)
with its own **area**. The classifier diffs the change against its base and
asks [`affected_areas.py`](../../.github/ci/affected_areas.py) whether any
changed path affects that area. If not, the workflow skips its expensive jobs
but still reports its aggregate check, so required checks never wait.

```mermaid
flowchart TD
    Change["Changed paths"]
    Rules{"affected_areas.py<br/>first matching rule"}
    Docs["Documentation only<br/>(doc/, docs/, *.md)"]
    Area["Areas affected"]
    Unknown["Unmatched path"]
    Run["Workflow runs<br/>its jobs"]
    Skip["Workflow skips its jobs;<br/>aggregate check passes"]

    Change --> Rules
    Rules --> Docs --> Skip
    Rules --> Area
    Rules --> Unknown -->|"affects every area"| Run
    Area -->|"this workflow's area"| Run
    Area -->|"other areas only"| Skip
```

| Area | Workflow | Examples of paths that select it |
| --- | --- | --- |
| `linux` | Linux compatibility | `platform_posix.cpp`, `src/platform/linux/`, SDL frontend, `docker/`, matchmaking server |
| `windows` | Windows compatibility baseline | `platform_windows.cpp`, `src/platform/windows/`, Win32/GDI frontend, Windows CI scripts, matchmaking server (since 1.1.0) |
| `mingw` | MinGW compatibility | `platform_windows.cpp`, `src/platform/windows/`, matchmaking server (since 1.1.0) |
| `android` | Android compatibility | `platform_posix.cpp`, `src/platform/android/`, SDL frontend, `tests/android/`, matchmaking server (since 1.1.0) |
| `macos` | macOS compatibility | `platform_posix.cpp`, `src/platform/apple/`, SDL frontend, `scripts/macos/`, `src/apps/vectorwar/macos/`, matchmaking server (since 1.1.0: its CTests run on every platform) |
| `e2e` | Native cross-platform E2E | Every platform adapter (`src/platform/apple/` since 1.1.0), `tests/e2e/` |
| `nat` | NAT traversal | `platform_posix.cpp`, `tests/nat/`, matchmaking server |
| `infra` | Infrastructure (its jobs; its trigger is a path filter) | `infra/`, matchmaking server |

The shared core, public header, build system, Vector War's portable core and
`tests/` select every platform plus `e2e` and `nat`; a change to the classifier
([`affected_areas.py`](../../.github/ci/affected_areas.py), its test, or
`classify-changes.yml`) selects everything, and so do
[`tested_merge.py`](../../.github/ci/tested_merge.py),
[`stack_scope.py`](../../.github/ci/stack_scope.py) and any unmatched path such
as `release-packages.yml`;
[`runner_availability.py`](../../.github/ci/runner_availability.py) selects
`macos` and `e2e`, and [`arm32_exec.sh`](../../.github/ci/arm32_exec.sh) selects
`android`. The other files under `.github/ci`, including
[`.github/ci/tests`](../../.github/ci/tests), select no build: the
[Repository rules](#repository-rules) workflow runs them on every PR. Manual
runs skip routing and run everything. Pushes to `master` skip area routing
but not the documentation-only rule: a push that changes only `doc/`, `docs/`
or `*.md` files runs nothing, and a push skips a workflow whose pull request
already ran it in full on the same tree (see
[Master runs after a tested merge](#master-runs-after-a-tested-merge)).
A pull request stacked on another one gets only the cheap checks until it
is next to merge (see [Stacked pull requests](#stacked-pull-requests)). The rules are tested by
[`test_affected_areas.py`](../../.github/ci/tests/test_affected_areas.py).

## Required checks

The `master` ruleset (**Master PR and CI baseline**) requires one stable
aggregate check per workflow, never individual matrix lanes: a lane skipped on
a documentation-only change never reports its expanded name, so requiring it
would wait forever. Each aggregate job (`final-report`) runs with
`if: always()` (the native E2E one only for pushes, manual runs and the
owner's own same-repository pull requests), fails if its classifier failed, passes at once for a change
outside its area, and otherwise requires every lane of its workflow, except
macOS lanes that GitHub gave no runner (see
[Missing macOS runners](#missing-macos-runners)).

```mermaid
flowchart LR
    Ruleset["master ruleset<br/>branch need not be<br/>up to date"]
    Ruleset --> L["Complete Linux<br/>compatibility"]
    Ruleset --> W["Complete Windows<br/>compatibility"]
    Ruleset --> M["Complete MinGW<br/>compatibility"]
    Ruleset --> A["Complete Android<br/>compatibility"]
    Ruleset --> Mac["Complete macOS<br/>compatibility"]
    Ruleset --> E["Complete native<br/>E2E matrix"]
    Ruleset --> N["Complete NAT<br/>traversal checks"]
```

A second ruleset, [Owner approval](#owner-approval), requires an approving
review; only the owner can bypass it, and the checks above have no bypass.

See also [CI gating and labels](Testing.md#ci-gating-and-labels).

## Platform compatibility workflows

Each builds GGPO, runs the platform's CTest suite (the
[shared tests](Testing.md#shared-tests) plus its own), and checks the
installed SDK with the C11 and C++98 consumers.

### Linux compatibility

Builds the repository's Ubuntu 24.04 image
([`docker/linux/Dockerfile`](../../docker/linux/Dockerfile)), then builds,
tests, installs and audits shared and static GGPO with each compiler; the GCC
lane also produces the DEB, RPM and tar.gz packages and installs the RPM in a
Fedora container (since 1.1.0). Details:
[Linux: CI lanes](Testing.md#linux-ci-lanes).

```mermaid
flowchart LR
    C["changes /<br/>classify"]
    subgraph SDK["Matrix: sdk (2)"]
        G["Linux gcc"]
        Cl["Linux clang"]
    end
    F["Complete Linux<br/>compatibility"]
    C --> SDK --> F
```

### Windows compatibility baseline

MSVC on `windows-2022`: two Release lanes (x64, Win32) and one x64 Debug lane,
each building both libraries, the x64 Release lane also linking `/MT`
consumers against a `/MT` static SDK (since 1.1.0); a comparison against the
frozen Windows baseline commit; and a header-only C11/C++98 compile check on Linux. Details:
[MSVC: CI lanes](Testing.md#msvc-ci-lanes) and
[MSVC: frozen baseline](Testing.md#msvc-frozen-baseline).

```mermaid
flowchart LR
    C["changes /<br/>classify"]
    subgraph B["Matrix: baseline (3)"]
        X["x64, Release"]
        W32["Win32, Release"]
        D["x64, Debug"]
    end
    Frozen["Frozen Windows<br/>baseline / candidate<br/>compatibility"]
    subgraph H["Matrix: portable-header (2)"]
        HG["gcc"]
        HC["clang"]
    end
    F["Complete Windows<br/>compatibility"]
    C --> B --> F
    C --> Frozen --> F
    C --> H --> F
```

### MinGW compatibility

MSYS2 MinGW-w64 for x64 and x86, plus a check that MinGW and MSVC builds never
mix toolchains. Details: [MinGW: CI lanes](Testing.md#mingw-ci-lanes) and
[MinGW: toolchain isolation](Testing.md#mingw-toolchain-isolation).

```mermaid
flowchart LR
    C["changes /<br/>classify"]
    subgraph S["Matrix: sdk (2)"]
        X["MinGW x64"]
        X86["MinGW x86"]
    end
    T["MinGW toolchain<br/>isolation"]
    F["Complete MinGW<br/>compatibility"]
    C --> S --> F
    C --> T --> F
```

### Android compatibility

NDK builds for each ABI, native execution of the test suite on ARM and x86_64
runners, SDK audits, API 21 and API 35 emulators, and the Vector War APK.
armeabi-v7a runs natively where the arm64 machine supports 32-bit ARM and
under qemu-user where it does not. Details:
[Android: CI lanes](Testing.md#android-ci-lanes).

```mermaid
flowchart LR
    C["changes /<br/>classify"]
    subgraph Build["Matrix: build (4)"]
        B1["arm64-v8a"]
        B2["armeabi-v7a"]
        B3["x86_64"]
        B4["arm64-v8a, Debug"]
    end
    subgraph Test["Matrix: test (4)<br/>arm64 / x86_64 runners"]
        T1["arm64-v8a"]
        T2["armeabi-v7a"]
        T3["x86_64"]
        T4["arm64-v8a, Debug"]
    end
    subgraph SDK["Matrix: sdk (3)"]
        S1["arm64-v8a"]
        S2["armeabi-v7a"]
        S3["x86_64"]
    end
    subgraph Emu["Matrix: emulator (2)"]
        E1["API 21"]
        E2["API 35"]
    end
    APK["Vector War APK"]
    subgraph Smoke["Matrix: APK smoke (2)"]
        A1["API 21"]
        A2["API 35"]
    end
    F["Complete Android<br/>compatibility"]
    C --> Build --> Test --> F
    C --> SDK --> F
    C --> Emu --> F
    C --> APK --> Smoke --> F
```

### macOS compatibility

One universal (arm64 + x86_64) build on `macos-15` with Xcode pinned, audited
for both slices and a macOS 11 minimum, plus the installed-SDK consumers. The
build tree is then tested on four runners at once, so every runner executes
exactly the same binaries. The tools CTest's files name stay bare names found
on each runner's `PATH` (`python3`; since #98 `cmake`, `cc` and `c++` for the
build contracts), because the Intel runners keep Homebrew in `/usr/local`, not
the build machine's `/opt/homebrew`. Details: [macOS: CI lanes](Testing.md#macos-ci-lanes).

```mermaid
flowchart LR
    C["changes /<br/>classify"]
    B["macOS universal<br/>build"]
    subgraph Test["Matrix: test (4)"]
        T1["macos-15<br/>Apple Silicon"]
        T2["macos-26<br/>Apple Silicon"]
        T3["macos-15-intel"]
        T4["macos-26-intel"]
    end
    F["Complete macOS<br/>compatibility"]
    C --> B --> Test --> F
```

## Interoperability workflows

### Native cross-platform E2E

Two GGPO peers on two different hosted runners, connected over an ephemeral
Tailscale network: every ordered pair of Linux, Windows (MSVC), Android and
macOS, each also against itself, with both test programs (the generic peer
and Vector War), plus MinGW against the others with the generic peer. The macOS pairs have their own matrix so
they can be capped separately. Pull requests run it only from branches in this
repository by the repository owner, because it uses repository secrets.
Details, including the scenario table: [Native cross-platform
qualification](CrossPlatformTesting.md#scenario-matrix).

```mermaid
flowchart LR
    C["changes /<br/>classify"]
    subgraph Builds["Peer builds"]
        BL["Build native<br/>Linux peer"]
        BW["Build native<br/>Windows peer"]
        BA["Build native<br/>Android peer"]
    end
    BM["Build native<br/>MinGW peer"]
    BMac["Build native<br/>macOS peer"]
    X["Matrix: execute<br/>44 jobs, max 12 at once<br/>Linux, Windows, MinGW,<br/>Android pairs"]
    XM["Matrix: execute-macos<br/>28 jobs, max 4 at once<br/>macOS against Linux,<br/>Windows, Android, macOS<br/>(macOS–macOS: Intel<br/>against Apple Silicon)"]
    F["Complete native<br/>E2E matrix"]
    C --> Builds
    C --> BM
    C --> BMac
    Builds --> X
    Builds --> XM
    BM --> X
    BMac --> XM
    X --> F
    XM --> F
    BM --> F
    BMac --> F
```

Each scenario is two adjacent matrix entries (role 1 hosts player 1, role 2
runs player 2 and validates). The caps keep a waiting role's partner next in
line and stay below the 20-job account limit; macOS jobs are capped at two
pairs, so at most four of the five macOS runners are held (when both
macOS–macOS pairs run together). A role of the main matrix waits up to 20
minutes for its partner; in the macOS matrix role 2 waits 12 minutes and
role 1 stops after 15, which also covers the match (since 2026-12-22; see
[macOS: execution](CrossPlatformTesting.md#macos-execution)). These invariants are
checked by [`test_e2e_matrix.py`](../../.github/ci/tests/test_e2e_matrix.py).
To retry a failed scenario, re-run the whole workflow: re-running only the
failed role leaves it waiting for a partner that already finished.

### NAT traversal

Linux network namespaces with emulated cone and symmetric NAT routers, the
real matchmaking server and Vector War's hole punching with relay fallback;
nine scenarios on one runner. Also runs weekly. Details:
[Matchmaking: testing](Matchmaking.md#testing) and
[NAT matrix results](Matchmaking.md#nat-matrix-results).

```mermaid
flowchart LR
    C["changes /<br/>classify"]
    N["NAT matrix"]
    F["Complete NAT<br/>traversal checks"]
    C --> N --> F
```

## Server and deployment workflows

### Infrastructure

Tests the Terraform configuration and the matchmaking server, builds the
server image, then, on a push to `master`, applies the real OCI
infrastructure and qualifies it with the public multi-platform game. A pull
request only runs the mocked checks, plus a Terraform plan when the owner opens
it from this repository; the plan uses the same pinned server image as the
apply, so it shows what the merge would change. Its push trigger also includes the
GGPO library and Vector War, so the deployed game is re-qualified whenever the
game code changes. Details: [Terraform README](../../infra/terraform/README.md).

```mermaid
flowchart LR
    C["changes /<br/>classify"]
    T["Terraform<br/>unit tests"]
    L["Terraform lint"]
    S["Matchmaking<br/>server tests"]
    I["Matchmaking<br/>server image"]
    V["Validate<br/>infrastructure<br/>and server"]
    P["Plan real<br/>infrastructure<br/>(PR only)"]
    A["Apply real<br/>infrastructure<br/>(push only)"]
    G["Qualify the deployed<br/>multi-platform game<br/>(push only)"]
    F["Complete<br/>infrastructure<br/>checks"]
    C --> T --> V
    C --> L --> V
    C --> S --> V
    C --> I --> V
    V --> P --> F
    V --> A --> G --> F
    V --> F
```

`Plan` and `Apply` call [Deploy matchmaking server](#deploy-matchmaking-server);
`Qualify the deployed multi-platform game` calls
[Public multi-platform game](#public-multi-platform-game) in required mode.

### Deploy matchmaking server

One Terraform job for the production environment, run with `plan`, `apply` or
`destroy` (manual runs choose; Infrastructure passes `plan` or `apply`). Runs
are serialized in the `deploy-matchmaking` concurrency group and not
cancelled once started; a newer run replaces one still waiting, so the latest
request is applied. Details: [Terraform README](../../infra/terraform/README.md).

```mermaid
flowchart LR
    Tf["Matchmaking server<br/>plan / apply / destroy"]
```

### Public multi-platform game

One real four-player Vector War match through the deployed server's DuckDNS
name: Linux, Windows (MSVC), Android (on an emulator) and macOS, every pair
forced through the relay. The preflight probes the lobby first; in `optional`
mode (manual default) a missing server is a clean skip, in `required` mode
(from Infrastructure) it fails. Details:
[Public multi-platform game](Testing.md#public-multi-platform-game).

```mermaid
flowchart LR
    P["Resolve DDNS and<br/>probe the public lobby"]
    subgraph Builds["Peer builds"]
        BL["Build Linux<br/>Vector War peer"]
        BW["Build Windows MSVC<br/>Vector War peer"]
        BA["Build Android<br/>Vector War peer"]
        BM["Build macOS<br/>Vector War peer"]
    end
    subgraph Play["Matrix: play (4)"]
        PL["Play as linux"]
        PW["Play as windows"]
        PA["Play as android"]
        PM["Play as macos"]
    end
    F["Complete public<br/>multi-platform game"]
    P --> Builds --> Play --> F
```

## Release and scheduled workflows

### Package release SDK

Pushing a `v*` tag builds every package, validates each one after extracting
or mounting it, and publishes them with `SHA256SUMS` to the GitHub Release.
The release notes start with
[`.github/release-notes.md`](../../.github/release-notes.md): a "What changes
in X.Y.Z" section, which each release replaces, then installing the unsigned
macOS app. GitHub's generated changelog follows. The section's heading and its
links to the upgrade guide at the tag must match `project()`'s version
([`test_release_version.py`](../../.github/ci/tests/test_release_version.py)). A tag must
match `project(GGPO VERSION …)` in [`CMakeLists.txt`](../../CMakeLists.txt)
(`vX.Y.Z` or `vX.Y.Z-rc.N`, published as a pre-release). Missing macOS
packages do not stop a tag's other packages from publishing
([Releases without macOS packages](#releases-without-macos-packages)). A
manual run is a dry run: it builds and validates everything and publishes
nothing; use it to
qualify packaging changes before a tag. The Linux SDK is built on Ubuntu 22.04
and audited at a glibc 2.35 ceiling; the Android SDK uses the pinned NDK r27.
Details: [Release packages](Build.md#release-packages).

```mermaid
flowchart LR
    subgraph SDKs["SDK packages"]
        L["Linux x86-64 SDK<br/>DEB, RPM, tar.gz"]
        W["Windows SDK<br/>Matrix: x64, x86"]
        M["Windows MinGW SDK<br/>Matrix: x64, x86"]
        A["Android SDK<br/>3 ABIs"]
        Mac["macOS universal<br/>SDK"]
    end
    subgraph Apps["Vector War"]
        VL["Linux x86-64"]
        VW["Windows<br/>Matrix: x64, x86"]
        VA["Android APK"]
        VM["macOS .dmg"]
    end
    Gate{"Every package built?<br/>Otherwise: only macOS<br/>missing, no runner or<br/>cancelled by the owner?"}
    Pub["Publish release<br/>assets<br/>(tag push only)"]
    None(["Nothing published"])
    SDKs --> Gate
    Apps --> Gate
    Gate -->|yes| Pub
    Gate -->|no| None
```

### Extended sanitizer qualification

Weekly and manual: production GGPO and the registered tests under Linux Clang
ASan + UBSan (the SDK tree; the Vector War tree is not built with sanitizers),
MSVC AddressSanitizer, and Android ASan + UBSan on an x86_64
emulator. Three independent jobs, no aggregate.

```mermaid
flowchart LR
    L["Linux ASan<br/>and UBSan"]
    W["Windows MSVC<br/>AddressSanitizer (x64)"]
    A["Android ASan and UBSan<br/>(x86_64 emulator)"]
```

### macOS network diagnostics

Manual only, for investigating the intermittent macOS loopback failures
(peers that never connect, a disconnect that never arrives). One universal
build, then the `network` and `embedder` CTest labels repeated (input
`iterations`, default 25) on every macOS runner type, with CTest running one
test at a time and three at a time: if failures appear only with three, the
tests interfere with each other. Four jobs run at once, so one of the five
macOS runners stays free.

[`macos_network_repeat.sh`](../../.github/ci/macos_network_repeat.sh) runs
every iteration with GGPO's log on (`ggpo.log=1`: every bind, send and
receive, per process) and samples `lsof -iUDP` once a second. Each job
uploads `diag/`:

| File | Contents |
| --- | --- |
| `ctest-<n>.txt` | CTest output of iteration `n` |
| `fail-<n>/` | For a failing iteration: GGPO's `log-<pid>.log` files and CTest's `LastTest.log` |
| `udp-sockets.txt` | Which process held which UDP port, each second |
| `failures.txt` | One line per failed test |

The job summary counts the failures per test. The job itself succeeds
whatever the tests do: its result is the evidence.

```mermaid
flowchart LR
    B["Universal build<br/>(macos-15)"] --> M["4 runner types<br/>x 1 or 3 at a time"]
    M --> L["iterations x<br/>ctest -L network|embedder<br/>with ggpo.log=1"]
    L --> E(["diag/: logs of each failure,<br/>UDP sockets, summary"])
```

## Policy workflows

### Classify changes

A reusable workflow (`workflow_call` only), so it has no runs of its own; it
appears inside each caller as `changes / classify`. It outputs `code=true`
when the caller's area is affected and the pull request is not stacked on
another one, always for manual runs, and for pushes to
`master` that change more than documentation, unless the pull request already
ran the caller in full on the same tree. See [Change routing](#change-routing) and
[Master runs after a tested merge](#master-runs-after-a-tested-merge).

### Owner approval

Since the fourth audit pass this is a repository ruleset, not a workflow. The
`Owner approval` ruleset on `master` requires one approving review from an
account with write access, which is only the owner, and a push dismisses it,
so an outside pull request needs a fresh approval after every push. The owner
(the admin role) may bypass this ruleset when merging a pull request, which
is how their own pull requests merge: GitHub offers "bypass rules" at the
merge button. The checks ruleset ([Required checks](#required-checks)) has no
bypass, so its checks still apply to every pull request.

Before, a workflow (`owner-approval.yml`) reported a required `Fork owner
approval` check. A pull request runs its own copy of a `pull_request` or
`pull_request_review` workflow, so it could change that check or add a job of
the same name that passed; `pull_request_target` would not stop the second.
The docs also said an approval survived later pushes, while the ruleset
already dismissed it.

### Repository rules

Runs every test in [`.github/ci/tests`](../../.github/ci/tests) on every PR,
documentation-only ones included, with no change routing and no build: every
rule listed under `ci_area_rules_contract` in
[Testing](Testing.md#shared-tests), from the CI area rules and the macOS
runner excuse to the release packaging pins, the workflow-expression scan, the
planning-trio structure and [`AGENTS.md`](../../AGENTS.md). One job, `Repository rules`, takes seconds.
The same tests also run in the platform builds as `ci_area_rules_contract`.

```mermaid
flowchart LR
    PR(["Pull request<br/>or push"]) --> Job["Repository rules<br/>python3 -m unittest<br/>discover .github/ci/tests"]
```

## Stacked pull requests

A stack (`gh stack`) bases each pull request on the branch of the one below
it; only the bottom one is based on `master`. Every merge to `master` makes
stack sync rebase every branch of the stack, so every pull request used to
re-run every workflow, about 400 jobs and 70 macOS jobs for a stack of seven,
although only the bottom one can merge next and the others are rebased and
tested again after each lower merge anyway.

[`stack_scope.py`](../../.github/ci/stack_scope.py), called by
[Classify changes](#classify-changes) on every pull request, gives full CI
only to a pull request that is next to merge:

| Pull request | CI |
| --- | --- |
| Based on `master` | Full |
| Based on a branch already merged into `master`, or deleted (the one below has just merged and GitHub has not retargeted it yet) | Full |
| Labelled `ci-full` (read live, so add the label and press **Re-run all jobs**; **Re-run failed jobs** keeps the classifier's stacked result and stays red) | Full |
| Any other stacked pull request | Cheap checks only: classifier, aggregate checks, [Repository rules](#repository-rules); the seven required aggregates fail (since audit pass 6) |
| The check cannot be made (API error) | Full |

```mermaid
flowchart TD
    PR(["pull request"]) --> Base{"base is master?"}
    Base -->|yes| Full(["full CI"])
    Base -->|no| Merged{"base branch merged<br/>into master or gone?"}
    Merged -->|yes| Full
    Merged -->|no| Label{"label ci-full?"}
    Label -->|yes| Full
    Label -->|no| Cheap(["cheap checks only:<br/>code=false, stacked=true;<br/>required aggregates fail"])
```

The `changes / classify` step summary says why a pull request is stacked, and
the classifier's `stacked` output makes each of the seven required aggregates
fail with "Stacked pull request: nothing was tested". Nothing is blocked
while the pull request is stacked, since the rulesets apply to `master` only.
Before the sixth audit pass those aggregates passed, and the passes still
counted after a retarget to `master`, so a stacked pull request could merge
with no build or test run (#90's checks were all green). Since the fifth audit pass the
[Native cross-platform E2E](#native-cross-platform-e2e) matrix runs on every
pull request like the other required checks; before, it started only for pull
requests based on `master`, so a stacked one never reported its required check.

**After a retarget, close and reopen the pull request** (or push to it).
Changing the base, by hand (`gh pr edit --base master`) or by GitHub when the
branch below is deleted, starts no workflow: GitHub sends `edited`, which the
required workflows don't listen to, because a title or description edit sends
the same event and would cancel running CI and report skipped, passing
required checks. The runs a reopen starts see the new base and give full CI; until then the
required checks stay red from the stacked runs.
[`test_gate_triggers.py`](../../.github/ci/tests/test_gate_triggers.py) keeps
every required workflow on every pull request and off `edited`, and every
required aggregate failing while stacked.

NAT traversal, the E2E matrix and
Infrastructure grant `pull-requests: read` for the label lookup. The rule is
tested in [`test_stack_scope.py`](../../.github/ci/tests/test_stack_scope.py).

## Master runs after a tested merge

The `master` ruleset does not require a branch to be up to date before it
merges, so a pull request's checks may have tested an older `master`. The run
on the `master` push is then the only test of the code that landed. When the
pull request was up to date, though, the merged tree is byte for byte the one
its checks tested, and running the same workflow again proves nothing.

Workflows that pass `skip-tested-merge: true` to
[Classify changes](#classify-changes) skip that duplicate run: Linux,
Windows, MinGW, Android and macOS compatibility, the native E2E matrix and
NAT traversal. Infrastructure does not, because its `master` run applies and
verifies the deployment.

```mermaid
sequenceDiagram
    participant PR as Pull request run
    participant A as Artifacts
    participant M as master push run
    PR->>PR: classify: area affected
    PR->>A: upload tested-tree-<tree of the checked-out merge>
    PR->>PR: every job runs and succeeds
    Note over M: merge lands
    M->>M: tested_merge.py: tree and second parent of the merge commit
    M->>A: find tested-tree-<that tree>
    alt same workflow, pull_request, this repository, head = second parent, every job succeeded
        M->>M: code=false: jobs skip, aggregate check passes
    else anything else, or any error
        M->>M: code=true: run everything
    end
```

[`tested_merge.py`](../../.github/ci/tested_merge.py) answers "already
tested" only when all of these hold; anything else, an API error included,
runs everything:

| Condition | Why |
| --- | --- |
| The push is a merge commit, and the recorded run tested its second parent | That parent is the pull request's head as merged; a later push to the pull request makes an older run irrelevant. Squash merges and direct pushes always run |
| The artifact name is the pushed commit's tree | Same tree, same code: nothing on `master` moved in between |
| The run is a `pull_request` run of the same workflow file, from this repository, that concluded `success` | A fork's run or another workflow's proves nothing for this one |
| Every job of that run succeeded | A job skipped because the area was not affected, or a macOS job excused for want of a runner, means that run did not test everything the push would |

The step summary of `changes / classify` links the pull-request run it
relied on. The classifier needs `actions: read`, so NAT traversal, which
limits its token, grants it. API waits for the rate limit are capped at one
minute. The records are kept 30 days. The rule is tested in
[`test_tested_merge.py`](../../.github/ci/tests/test_tested_merge.py).

## Missing macOS runners

GitHub's free macOS runners are often unavailable: a job that waits too long
ends cancelled, with no runner, no steps, and the annotation "The job was not
acquired by Runner of type hosted even after multiple attempts". "Complete
macOS compatibility" and "Complete native E2E matrix" do not fail for that
reason alone. When a macOS lane did not succeed, they run
[`runner_availability.py`](../../.github/ci/runner_availability.py) on the
run's jobs and pass only if every unsuccessful macOS job is one of:

| Job | Excused when |
| --- | --- |
| Any job on a `macos-*` runner | It was never acquired: no runner, no steps, and the "not acquired" annotation; or, while the run itself was not cancelled, cancelled with no runner and no steps but no annotation (GitHub does not always add it) |
| A job that needs it | It was skipped because that job was never acquired |
| The other role of a native E2E pair | Its macOS partner was never acquired, so it failed or timed out waiting |
| Every macOS pair of the native E2E matrix | The macOS build was never acquired. GitHub then does not expand the pair matrix and reports one skipped job named `macos / ${{ matrix.fixture }} / ...`, so the script takes the pairs from the manifest's list (`MACOS_SCENARIOS` in [`validate_manifest.py`](../../tests/e2e/validate_manifest.py)) instead of from job names (run 50865024688) |

Everything else still fails: a macOS job that got a runner and then failed
or was cancelled (unless the run was cancelled by hand, below), and a runner
shortage on any other platform. The aggregate jobs pass `RUN_CANCELLED: ${{ job.status == 'cancelled' }}`
(status functions such as `cancelled()` are allowed only in `if:`): a
person cancels the whole run, so a job GitHub cancelled without a runner and
without the annotation counts as missing only while that is `false` (run
50642617324 had two such macOS roles).

Since 1.1.0 cancelling the run by hand is the owner's waiver for macOS. Both
aggregates run their checks on a cancelled run too (`if: always()`), and the
script finds the cancel in GitHub's annotation on the cancelled jobs, "The run
was canceled by @irregularthanis"; only the repository owner's cancel counts.
`cancelled()` can't tell: the aggregate job starts after the cancellation, so
it is false there (run 51229108503). Every cancelled macOS job is then excused, whether it was queued or running, along with the
partners and skipped jobs that follow from it. Every other job must still have
passed. GitHub can only cancel a whole run, so cancel the native E2E run only
once its non-macOS pairs have finished; a pair still running when you cancel
fails the gate. The run shows the "macOS not qualified" warning
([`test_run_cancelled_flag.py`](../../.github/ci/tests/test_run_cancelled_flag.py),
`CancelledByHand` in
[`test_runner_availability.py`](../../.github/ci/tests/test_runner_availability.py)). A run that passes
this way shows a "macOS not qualified" warning, and the E2E manifest lists the
pairs that did not run under `excused_no_macos_runner`.

```mermaid
flowchart TD
    Lane{"macOS lanes<br/>all succeeded?"} -->|yes| Pass(["Pass"])
    Lane -->|no| Script["runner_availability.py<br/>reads this run's jobs<br/>and annotations"]
    Script --> Q{"Every failure:<br/>no runner, or skipped<br/>or partner because<br/>of one?"}
    Q -->|yes| Warn(["Pass with a<br/>macOS not qualified<br/>warning"])
    Q -->|no| Fail(["Fail"])
```

The aggregate jobs need `actions: read` (the run's jobs) and `checks: read`
(their annotations). The rule is tested on recorded job data in
[`test_runner_availability.py`](../../.github/ci/tests/test_runner_availability.py).

### Releases without macOS packages

Since 1.1.0 a tag publishes the other platforms when the two macOS package
jobs ("macOS universal SDK", "macOS Vector War") cannot finish. The publish
job runs after every package job, finished or not (`if: always()`), and its
first step passes if every package succeeded; otherwise it runs
`runner_availability.py --scope release`. That scope uses the same two
excuses as above, and nothing else:

| A package job that did not succeed | Release |
| --- | --- |
| A macOS package that never got a runner | Excused; published without it |
| A macOS package, when the owner cancelled the run by hand | Excused; published without it |
| A macOS package that ran and failed, or was cancelled by anyone else | Nothing is published |
| Any other package, for any reason, including a cancel by hand | Nothing is published |

So when the macOS jobs sit queued, wait until every other package has
finished, then cancel the run: the publish job still runs and uploads the
rest. The release text then opens with a line naming what is missing ("Not
in this release: the macOS SDK and Vector War for macOS"), and the run shows
a "macOS packages not built" warning. `SHA256SUMS` covers the files that
were published. The rule is tested in `ReleasePackages` in
[`test_runner_availability.py`](../../.github/ci/tests/test_runner_availability.py)
and `PublishWithoutMacOS` in
[`test_release_packaging.py`](../../.github/ci/tests/test_release_packaging.py).

The script reads the API through the E2E transport in
[`rendezvous.py`](../../tests/e2e/rendezvous.py), so it retries GitHub 5xx
and waits out the repository's shared API rate limit (up to 5 minutes)
instead of failing the check: it runs when the queue is congested, which is
when that limit is most likely spent. The macOS aggregate therefore checks
out `tests/e2e` as well as `.github/ci`. If listing the run's jobs still
fails with a 5xx at 100 per page, the script lists them again at 50, then 25:
run 50642617324 answered 502 at 100 every time and worked at 50.

## Runners, concurrency and cost

- **Runners:** `ubuntu-24.04`, `ubuntu-24.04-arm` (Android ARM execution and
  E2E peers), `windows-2022`, `macos-15`, `macos-26`, `macos-15-intel`,
  `macos-26-intel`. The repository is public, so hosted minutes are free; the
  account runs at most 20 jobs at once, 5 of them macOS.
- **Stacks:** only the pull request next to merge gets full CI (see
  [Stacked pull requests](#stacked-pull-requests)).
- **Duplicate runs:** a `master` push skips the testing workflows its pull
  request already ran in full on the same tree (see
  [Master runs after a tested merge](#master-runs-after-a-tested-merge)).
- **Superseded runs:** the per-change workflows share one concurrency group
  per pull request, so a new push cancels the previous run. Runs on `master`
  and manual runs are not cancelled once started. Deploy and the public game
  serialize in their own groups the same way. A group holds one waiting run:
  when a newer run joins, GitHub cancels the one still waiting to start, so a
  quick series of `master` pushes tests the first and the last.
- **Caps:** the E2E matrices are capped (12 and 4 jobs) so paired roles can't
  deadlock the job limit; the macOS test matrix holds at most four macOS jobs.
- **Typical wall-clock times** of recent `master` runs, including runner
  queueing: Linux, MinGW and NAT traversal 2–3.5 minutes; Windows and Android
  about 4–5; macOS 3.5–4.5; the E2E matrices 5–7; the public game about 4.

## Running a workflow by hand

Actions → choose the workflow → **Run workflow**. A manual run skips change
routing and runs every job.

| Workflow | Useful inputs |
| --- | --- |
| Any compatibility workflow, E2E, NAT | none |
| Public multi-platform game | `mode` (`optional` skips if the server is down; `required` fails), `server` (`HOST:PORT`; empty uses the DuckDNS name) |
| Deploy matchmaking server | `action` (`apply`, `plan`, `destroy`) |
| Package release SDK | none; always a dry run |
| Extended sanitizer qualification | none |
