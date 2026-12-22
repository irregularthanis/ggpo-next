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
- [ ] M1: Library robustness (A1–A9).
- [ ] M2: Build and release (B1–B6).
- [ ] M3: CI and the E2E harness (C1–C3, C5–C7).
- [ ] M4: Terraform placement (D1–D3).
- [ ] M5: Vector War and the matchmaking client (E1–E2).

## Evidence ledger

| Milestone | Command | Platform | Result |
| --- | --- | --- | --- |
| M0 | Four read-only reviews of `master` at `dd7857f` | Linux | 66 findings (63 distinct); the severe ones re-checked against the code |
| M0 | `python3 -m unittest discover -s .github/ci/tests`; anchor check of every changed document | Linux | 134 tests pass; 0 bad anchors |
