# TECH_PLAN — Code follow-ups from the 1.1.0 documentation pass

Status: Merged (#72, 2026-12-22)

[Product brief](PRD.md) · [Progress](PROGRESS.md)

## Contents

- [Verified baseline](#verified-baseline)
- [Design](#design)
- [Tests](#tests)
- [Decisions](#decisions)

## Verified baseline

- `ggpo_client_chat(GGPOSession *, char *)` in [`main.cpp`](../../../src/lib/ggpo/main.cpp)
  called `GGPOSession::Chat`, whose only definition was the base no-op in
  [`backend.h`](../../../src/lib/ggpo/backends/backend.h). No header, test,
  sample or `.def` file names either.
- A Release shared Linux build exports `_Z16ggpo_client_chatP11GGPOSessionPc`;
  [`check_exports.py`](../../../tests/baseline/linux/check_exports.py) matches
  only `\bggpo_…$`, so it passed.
- [`sanitizer-qualification.yml`](../../../.github/workflows/sanitizer-qualification.yml)
  builds Android with `-fsanitize=address,undefined` and no
  `-fno-sanitize-recover`, so UBSan recovers unless `UBSAN_OPTIONS` says
  `halt_on_error=1`; the emulator step set no options, and
  [`run_on_device.py`](../../../tests/android/run_on_device.py) would not have
  forwarded them.
- LLVM 18 [`lsan_common.h`](https://github.com/llvm/llvm-project/blob/release/18.x/compiler-rt/lib/lsan/lsan_common.h#L37)
  sets `CAN_SANITIZE_LEAKS 0` for Android below API 28, and
  [`asan_flags.cpp`](https://github.com/llvm/llvm-project/blob/release/18.x/compiler-rt/lib/asan/asan_flags.cpp#L138)
  then dies on `detect_leaks=1`.
- No workflow selects tests with `ctest -L`.

## Design

| Artifact | Change |
| --- | --- |
| [`ggponet.h`](../../../src/include/ggponet.h) | `ggpo_set_frame_delay` and `ggpo_log` comments rewritten; no declaration changes |
| [`main.cpp`](../../../src/lib/ggpo/main.cpp), [`backend.h`](../../../src/lib/ggpo/backends/backend.h) | `ggpo_client_chat` and `GGPOSession::Chat` removed |
| [`check_exports.py`](../../../tests/baseline/linux/check_exports.py) | Fails on `_+Z<n>ggpo_…` symbols |
| [`sanitizer-qualification.yml`](../../../.github/workflows/sanitizer-qualification.yml) | Android emulator step sets `ASAN_OPTIONS=halt_on_error=1`, `UBSAN_OPTIONS=halt_on_error=1:print_stacktrace=1` |
| [`run_on_device.py`](../../../tests/android/run_on_device.py) | `forwarded_environment()` also forwards `ASAN_OPTIONS` and `UBSAN_OPTIONS` |
| [`tests/CMakeLists.txt`](../../../tests/CMakeLists.txt) | `cross_host_*` labelled `portable;e2e` |
| [`deploy-matchmaking.yml`](../../../.github/workflows/deploy-matchmaking.yml) | `container_image` description |
| Testing, Developer Guide (EN, JA), README (EN, JA) | Sanitizer options, labels, exports rule, upgrade row |

```mermaid
flowchart LR
    Env["Android job env<br/>ASAN_OPTIONS, UBSAN_OPTIONS"] --> Ctest["ctest"]
    Ctest --> Launcher["run_on_device.py<br/>forwarded_environment()"]
    Launcher -->|"adb shell VAR=… ./test"| Test["instrumented test"]
    Test -->|"UBSan finding,<br/>halt_on_error=1"| Fail(["non-zero exit:<br/>test fails"])
```

The launcher before and after:

```python
# before: only GGPO_* and VW_HEADLESS_* reached the device
if not name.startswith(("GGPO_", "VW_HEADLESS_")) or name in (...launcher-only...):
    continue

# after: the sanitizer options too
if name in LAUNCHER_ONLY:
    continue
if not (name.startswith(FORWARDED_PREFIXES) or name in FORWARDED_NAMES):
    continue
```

## Tests

| Test | Checks |
| --- | --- |
| [`test_android_sanitizer_options.py`](../../../.github/ci/tests/test_android_sanitizer_options.py) | The launcher forwards both options and nothing else new; the Android job sets `halt_on_error=1` for both and no `detect_leaks=1` |
| [`test_test_labels.py`](../../../.github/ci/tests/test_test_labels.py) | Every fixed-name `add_test` has `LABELS`; the `cross_host_*` ones are `portable;e2e` |
| `linux_exports`, `macos_exports`, `android_exports` | The mangled-symbol rule, through the existing check |

## Decisions

| ID | Decision | Why |
| --- | --- | --- |
| D1 | Remove `ggpo_client_chat` rather than declare it | It never did anything and was never declared; declaring it would add API for a feature that does not exist |
| D2 | Use the Linux sanitizer options on Android | One rule for every sanitizer job: any finding fails |
| D3 | One pull request for the five follow-ups | They are small, independent and come from the same review |
| D4 | Leave `detect_leaks` out on Android | Below API 28 the runtime has no LeakSanitizer and `detect_leaks=1` aborts every process at startup |
