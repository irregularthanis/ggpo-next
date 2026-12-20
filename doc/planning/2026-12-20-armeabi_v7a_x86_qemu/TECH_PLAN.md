# TECH_PLAN — armeabi-v7a tests under qemu on x86_64

Status: In review

[Product brief](PRD.md) · [Progress](PROGRESS.md)

## Contents

- [Verified baseline](#verified-baseline)
- [Design](#design)
- [Before and after](#before-and-after)
- [Tests](#tests)
- [Decisions](#decisions)

## Verified baseline

| Fact | Where |
| --- | --- |
| The failing runs reported `mode=qemu`, then every binary aborted with "error setting PER_LINUX32 personality: Invalid argument" and "qemu: uncaught target signal 6" | job logs in the [PRD](PRD.md#motivation) |
| The probe only checked that the binary starts | [`arm32_exec.sh`](../../../.github/ci/arm32_exec.sh) `refused()` |
| The same armeabi-v7a binaries passed under `qemu-arm-static` on an x86_64 host, 35/35 | #57 evidence (docker, `seccomp=unconfined` for the container only) |
| The test binaries are static ARM EABI5 and need no Android sysroot | `file` on the build tree, #57 |

## Design

| Artifact | Change |
| --- | --- |
| [`android-compatibility.yml`](../../../.github/workflows/android-compatibility.yml) | armeabi-v7a test lane `runner: ubuntu-24.04`; comments |
| [`arm32_exec.sh`](../../../.github/ci/arm32_exec.sh) | New `crashed()`: after qemu registration the probe must not be killed by a signal, else a clear error; header explains why x86_64 |
| [`test_arm32_exec.py`](../../../.github/ci/tests/test_arm32_exec.py) | New cases; the `sudo` stub can stand in for the kernel |

```mermaid
flowchart LR
    Probe["Start one<br/>armeabi-v7a binary"] --> Q{"Exec format<br/>error?"}
    Q -->|no| Native(["mode=native"])
    Q -->|"yes (x86_64)"| Qemu["Install qemu-user-static,<br/>register qemu-arm"] --> Again{"Starts now?"}
    Again -->|no| Fail(["Fail"])
    Again -->|yes| Crash{"Killed by<br/>a signal?"}
    Crash -->|yes| Fail
    Crash -->|no| Emu(["mode=qemu:<br/>CTest unchanged"])
```

## Before and after

```yaml
# before
- {abi: armeabi-v7a, config: Release, runner: ubuntu-24.04-arm}
# after
- {abi: armeabi-v7a, config: Release, runner: ubuntu-24.04}
```

```bash
# before: starting was enough
if refused "$probe"; then
  echo "::error::32-bit ARM executables still cannot run after registering qemu-arm" >&2
  exit 1
fi
report qemu

# after: it must also not crash
if refused "$probe"; then ...; fi
if crashed "$probe"; then
  echo "::error::32-bit ARM executables start under qemu-arm but crash; ..." >&2
  exit 1
fi
report qemu
```

## Tests

| Test | Cases |
| --- | --- |
| [`test_arm32_exec.py`](../../../.github/ci/tests/test_arm32_exec.py) | New: a probe that runs under qemu reports `mode=qemu`; a probe that aborts under qemu (the CI failure) fails with the crash message and its output, and fails against the previous script; the armeabi-v7a lane runs on `ubuntu-24.04`. Existing cases unchanged |

## Decisions

| ID | Decision | Choice |
| --- | --- | --- |
| T1 | Runner | x86_64 always, chosen by the owner over keeping arm64 with an x86 fallback job |
| T2 | Native path | Kept in the script, so a capable host (or a local machine) still runs natively |
| T3 | Crash check | Only after switching to qemu: a native crash is a test failure for CTest to report |
