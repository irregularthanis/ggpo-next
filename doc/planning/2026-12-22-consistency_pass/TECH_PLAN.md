# TECH_PLAN — Repository consistency pass before 1.1.0

Status: Merged (#73, #74, #75, 2026-12-22)

[Product brief](PRD.md) · [Progress](PROGRESS.md)

## Contents

- [Verified baseline](#verified-baseline)
- [Design](#design)
- [Tests](#tests)
- [Decisions](#decisions)

## Verified baseline

- `SyncTestBackend::Logv(char *, va_list)` hides `GGPOSession::Logv(const char *, va_list)`,
  so `ggpo_logv` reaches the global `::Logv` (`log-<pid>.log`) instead.
- `GameInput::bits` is `GAMEINPUT_MAX_BYTES * GAMEINPUT_MAX_PLAYERS` = 18 bytes;
  `Peer2PeerBackend` pushes `_input_size * _num_players` bytes into it for
  spectators, and `Sync::GetConfirmedInputs` `memset`s that many.
- `properties.cmake` defaults `CMAKE_BUILD_TYPE` only when
  `CMAKE_CONFIGURATION_TYPES` is unset, but the root `CMakeLists.txt` sets it
  first; `target_link_options` (MinGW) needs CMake 3.13 while the minimum is 3.10.
- `build_in_container.py` builds the SDK tree with `GGPO_BUILD_VECTORWAR=OFF`
  and runs the Vector War tree with `-R 'gui_host_contract|legend_contract|start_form_contract'`.
- In v1.0.0 a SyncTest mismatch already continued the session after the dialog.
- The 2026-12-15 `deploy-matchmaking.yml` dispatch (49439330214) ran a plan
  only, so internet play M6-T01 stays open.

## Design

Three stacked pull requests, docs first:

| PR | Milestone | Changes |
| --- | --- | --- |
| 1 | M0 | Comments and docs only: `ggponet.h`, `platform.h`, API, Networking, Runtime, Build, Testing, CI workflows, Developer Guide (EN, JA), Terraform and the example tfvars, workflow comments, trio statuses, `AGENTS.md` wording |
| 2 | M1 | SyncTest `Logv` override and mismatch messages; reject inputs that do not fit; CMake default build type and minimum; with their tests and docs |
| 3 | M2 | Linux CI runs every Vector War test; the Apple adapter selects `e2e`; labels on prefixed tests; Infrastructure path filter |

```mermaid
flowchart LR
    Audit["4 reviews,<br/>79 findings"] --> Verify["checked<br/>against code"]
    Verify --> M0["PR 1: docs<br/>and comments"]
    M0 --> M1["PR 2: code<br/>fixes"]
    M1 --> M2["PR 3: CI<br/>gaps"]
```

A docs fix that only becomes true with PR 2 or PR 3 lands in that PR.

## Tests

| Milestone | Tests |
| --- | --- |
| M0 | Anchor and link check through the GitHub markdown API; `.github/ci/tests` |
| M1 | New contracts for the SyncTest log and the input limit; existing suites |
| M2 | New routing and label cases in `.github/ci/tests` |

## Decisions

| ID | Decision | Why |
| --- | --- | --- |
| D1 | Fix SyncTest's `Logv` in code, not the docs | The guide's advice to diff `synclogs/` only works with it |
| D2 | Reject a session whose inputs do not fit, and document the limits | A silent overrun is worse than an error code |
| D3 | Keep `/GL`; say the static library needs VS 2022 (v143) or newer, and clang-cl uses the DLL | Keeps the 1.0.0 build flags |
| D4 | Three stacked drafts: docs, code, CI | Reviewable apart; the docs PR changes no behavior |
| D5 | Tick only tasks with evidence; list the rest in each Status line | A merged PR does not prove every follow-up task |
