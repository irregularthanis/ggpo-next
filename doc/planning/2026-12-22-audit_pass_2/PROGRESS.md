# PROGRESS — Second repository audit before 1.1.0

Status: In review

[Product brief](PRD.md) · [Technical plan](TECH_PLAN.md)

## Contents

- [Milestones](#milestones)
- [Evidence ledger](#evidence-ledger)

## Milestones

- [x] M0-T01: Statuses and CI evidence for the 2026-12-22 trios; Decisions for
  `2026-12-19-e2e_pair_wait`; the internet_play deploy design after the pin.
- [x] M0-T02: Docs: HELLO reserved, automatic applies, sanitizer and Android
  lane scope, who runs secret-using jobs, deployment cleanup, CMake 3.15 for
  `cmake --install`, build options, the Android archive tree, ignored
  save/load results, spectator disconnect flags, handles per backend.
- [x] M0-T03: A table of contents in `tests/baseline/windows/README.md`.
- [ ] M0-T04: Pull-request CI green.
- [x] M1-T01: Packets and peers: `Input` messages validated before use (A2);
  a spectator that stops acknowledging is disconnected (A1); spectators get
  the goodbye and a 5 s timeout (A7); timers compare elapsed time (A9); no
  interrupted event when the notice is due at the timeout (A9).
- [x] M1-T02: Arguments: `num_players`, SyncTest `frames`, input buffers and
  negative frame delays rejected (A3–A5, A9); app messages keep a departed
  player's handle (A9).
- [x] M1-T03: SyncTest: no copy from a null save (A8), saved frames freed,
  a frame counted once (A9); `UdpProtocol` frees its held-back packet; a log
  file that cannot be opened is skipped (A9).
- [x] M1-T04: GGPO's own random source; `DllMain` only in `GGPO.dll` (A6).
- [x] M1-T05: Tests (`robustness_contract`, new `public_api_contract` and
  `app_message_api_contract` cases, `<platform>_spectator_host_*`), each
  failing on the 1.0.0 code; docs (API, Networking, Testing, header comments,
  Developer Guide EN/JA).
- [ ] M1-T06: Pull-request CI green.
- [ ] M2: Build and release (B1–B6).
- [ ] M3: CI and the E2E harness (C1–C3, C5–C7).
- [ ] M4: Terraform placement (D1–D3).
- [ ] M5: Vector War and the matchmaking client (E1–E2).

## Evidence ledger

| Milestone | Command | Platform | Result |
| --- | --- | --- | --- |
| M0 | Four read-only reviews of `master` at `dd7857f` | Linux | 66 findings (63 distinct); the severe ones re-checked against the code |
| M0 | `python3 -m unittest discover -s .github/ci/tests`; anchor check of every changed document | Linux | 134 tests pass; 0 bad anchors |
| M1 | `ctest -j2` in a Debug build with the fixes | Linux (GCC 16) | 66 of 66 pass (63 before, plus `robustness_contract` and the two spectator tests) |
| M1 | Each new section against the 1.0.0 library (`git stash` of `src/lib`, `ring_buffer.h` kept for `capacity()`) | Linux | `robustness_contract`: `input` and `queue` exit 1 on an assertion, `wrap` and `notify` fail their checks. `public_api_contract`: `limits` and `failed-save` crash (SIGSEGV), `inputs` fails 8 checks, `count-frames` counts the frame twice. `app_message_api_contract`: 3 checks fail. Spectator close and silent: no disconnect within 1 s and 8 s |
| M1 | The four new or extended test programs with `-fsanitize=address,undefined` | Linux | All pass; no leak or undefined-behaviour report |
| M1 | `python3 -m unittest discover -s .github/ci/tests` | Linux | 134 tests pass |
