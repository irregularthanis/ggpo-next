# TECH_PLAN — armeabi-v7a probe fails clearly when qemu cannot run the tests

Status: Merged (#66, 2026-12-20)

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
| The failing runs reported `mode=qemu`, then every binary printed "error setting PER_LINUX32 personality: Invalid argument" and "qemu: uncaught target signal 6" | job logs in the [PRD](PRD.md#motivation) |
| `refused()` only distinguishes "kernel refused" from "started" | [`arm32_exec.sh`](../../../.github/ci/arm32_exec.sh) |
| On an x86_64 runner with qemu-arm registered, the armeabi-v7a suite ran with `mode=qemu`, 37/38 passing; the 38th was these tests, which assumed a host that refuses ARM | run 50640497344 (#65, closed) |

## Design

| Artifact | Change |
| --- | --- |
| [`arm32_exec.sh`](../../../.github/ci/arm32_exec.sh) | New `crashed()`: after qemu is registered, the probe must not be killed by a signal; otherwise `::error::` with its output and the remedy |
| [`test_arm32_exec.py`](../../../.github/ci/tests/test_arm32_exec.py) | The `sudo` stub can stand in for the kernel; new qemu-success and qemu-abort cases; the cases skip unless the host really refuses a 32-bit ARM executable |

```mermaid
flowchart LR
    Probe["Start one<br/>armeabi-v7a binary"] --> Q{"Exec format<br/>error?"}
    Q -->|no| Native(["mode=native"])
    Q -->|yes| Qemu["Install qemu-user-static,<br/>register qemu-arm"] --> Again{"Starts now?"}
    Again -->|no| Fail(["Fail: re-run"])
    Again -->|yes| Crash{"Killed by<br/>a signal?"}
    Crash -->|yes| Fail
    Crash -->|no| Emu(["mode=qemu"])
```

## Before and after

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
  echo "::error::32-bit ARM executables start under qemu-arm but crash; this machine has no AArch32 support, so re-run the job to get another machine" >&2
  exit 1
fi
report qemu
```

## Tests

| Test | Cases |
| --- | --- |
| [`test_arm32_exec.py`](../../../.github/ci/tests/test_arm32_exec.py) | New: a probe that runs under qemu reports `mode=qemu`; a probe that aborts under qemu fails with the crash message and its output (fails against the previous script). Existing cases unchanged; the class now skips unless the kernel refuses a 32-bit ARM executable |

## Decisions

| ID | Decision | Choice |
| --- | --- | --- |
| T1 | Runner | Native arm64 kept, by the owner's choice |
| T2 | Crash check | Only after switching to qemu; a native crash is a test failure for CTest to report |
| T3 | Skip rule | Test the host directly (run an ARM ELF) instead of assuming every x86_64 Linux refuses it: machines with qemu-user-binfmt run it |
