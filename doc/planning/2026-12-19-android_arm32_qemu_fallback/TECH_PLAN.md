# TECH_PLAN — armeabi-v7a tests on any arm64 runner

Status: Merged (#57, 2026-12-19)

[Product brief](PRD.md) · [Progress](PROGRESS.md)

## Contents

- [Verified baseline](#verified-baseline)
- [Design](#design)
- [Before and after](#before-and-after)
- [Tests](#tests)
- [Decisions](#decisions)

## Verified baseline

| Fact | Evidence |
| --- | --- |
| The failure is the kernel refusing the binary | CTest: `ggpo_android_public_layout: 1: Syntax error: word unexpected` (the shell fallback after ENOEXEC); Python: `OSError: [Errno 8] Exec format error` |
| The binaries are static | `file`: `ELF 32-bit LSB executable, ARM, EABI5 version 1 (SYSV), statically linked` |
| They pass under qemu-user | Artifact `android-build-armeabi-v7a-Release` from run 50522074815, on x86_64 under `qemu-arm-static` 8.2.2 (Ubuntu 24.04): 35/35 CTest tests pass in 20.8 s |

The local run swapped each binary for a `qemu-arm-static` wrapper instead of
registering `binfmt_misc` on the workstation, and ran Docker with
`--security-opt seccomp=unconfined`: Android's libc calls `personality()` at
start-up, which Docker's default seccomp profile blocks. Hosted runner VMs
have no such filter.

## Design

| Artifact | Change |
| --- | --- |
| [`arm32_exec.sh`](../../../.github/ci/arm32_exec.sh) | Starts a probe binary; on ENOEXEC installs `qemu-user-static`, registers `qemu-arm` (flag `F`) when the package did not, re-probes; reports `mode=native` or `mode=qemu` |
| [`android-compatibility.yml`](../../../.github/workflows/android-compatibility.yml) | Test job: unpack, then the probe (armeabi-v7a only), then CTest |
| [`affected_areas.py`](../../../.github/ci/affected_areas.py) | The script routes to `android` |
| [Testing.md: Android CI lanes](../../architecture/Testing.md#android-ci-lanes), [CIWorkflows.md](../../architecture/CIWorkflows.md) | The fallback, with a diagram |

```mermaid
flowchart LR
    Probe["Start one<br/>armeabi-v7a binary"] --> Q{"Exec format<br/>error?"}
    Q -->|no| Native(["mode=native"])
    Q -->|yes| Qemu["Install qemu-user-static,<br/>register qemu-arm"] --> Again{"Starts now?"}
    Again -->|yes| Emu(["mode=qemu"])
    Again -->|no| Fail(["Fail"])
```

## Before and after

```yaml
# before
      - name: Run the full CTest suite natively
        run: |
          uname -m
          tar -xzf android-build.tar.gz
          ctest --test-dir build/android --output-on-failure --timeout 180

# after
      - name: Unpack the build tree
        run: |
          uname -m
          tar -xzf android-build.tar.gz
      - name: Run 32-bit ARM natively, or under qemu where the runner cannot
        if: matrix.abi == 'armeabi-v7a'
        run: .github/ci/arm32_exec.sh build/android/bin/*/${{ matrix.config }}/ggpo_android_public_layout
      - name: Run the full CTest suite
        run: ctest --test-dir build/android --output-on-failure --timeout 180
```

## Tests

[`test_arm32_exec.py`](../../../.github/ci/tests/test_arm32_exec.py) runs the
script with a stub `sudo` and a fake `binfmt_misc` directory (`BINFMT_DIR`),
on x86_64 Linux, which refuses a 32-bit ARM ELF header like an AArch32-less
arm64 machine:

| Case | Expected |
| --- | --- |
| A probe that starts | `mode=native`, no `sudo` |
| A refused probe | Installs `qemu-user-static`, writes the `qemu-arm` registration (magic, mask, `F`); fails because the stub registered nothing real |
| `qemu-arm` already registered | No second registration |
| No `binfmt_misc` mounted | Mounts it |
| Workflow | The armeabi-v7a probe runs before CTest |

Plus `test_arm32_exec_runs_the_android_workflow` in
[`test_affected_areas.py`](../../../.github/ci/tests/test_affected_areas.py).
The workflow and routing tests fail against the previous files.

## Decisions

| ID | Decision | Choice |
| --- | --- | --- |
| T1 | Native or emulated | Probe, then qemu only where needed (owner's choice) |
| T2 | How emulation reaches the binaries | `binfmt_misc`, not `CMAKE_CROSSCOMPILING_EMULATOR`: Python harnesses copy and start the binaries themselves |
| T3 | Register `qemu-arm` by hand | Only when the package did not: Debian may skip it on arm64 hosts, assuming native support |
