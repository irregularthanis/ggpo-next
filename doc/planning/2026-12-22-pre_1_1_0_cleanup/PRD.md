# PRD — Code follow-ups from the 1.1.0 documentation pass

Status: Merged (#72, 2026-12-22)

[Technical plan](TECH_PLAN.md) · [Progress](PROGRESS.md)

## Contents

- [Motivation](#motivation)
- [Outcomes](#outcomes)
- [Out of scope](#out-of-scope)

## Motivation

The documentation pass before 1.1.0 ([embedder support U-T04](../2026-12-14-embedder_support/PROGRESS.md))
compared every guide with the code and found five problems in code and
workflows rather than in the documents:

| Finding | Effect |
| --- | --- |
| `ggponet.h` comments still say the log goes to `quark.log` and that frame delay is set once | Embedders reading the header get the 1.0.0 behavior |
| `ggpo_client_chat` is defined in `main.cpp` but declared nowhere | Linux, macOS and Android export a C++-mangled no-op (`_Z16ggpo_client_chatP11GGPOSessionPc`) that the export check cannot see |
| The weekly Android ASan+UBSan job sets no sanitizer options and its launcher forwards only `GGPO_*` and `VW_HEADLESS_*` | An Android UBSan finding is printed and the test still passes |
| The four `cross_host_*` contracts have no CTest label | `ctest -L portable` skips them |
| `deploy-matchmaking.yml` says an empty `container_image` deploys `:latest` | It deploys the digest pinned in `envs/prod/variables.tf` |

## Outcomes

- The header comments describe 1.1.0: `ggpo.log`, `log-<pid>.log`,
  `ggpo.log.timestamps`, and raising or lowering the frame delay mid-session.
- `ggpo_client_chat` is gone, and the export check fails on any future
  C++-mangled global `ggpo_*` function.
- The Android sanitizer job fails on a UBSan finding, as Linux does.
- Every test registered under a fixed name has a label, and a repository rule
  keeps it that way.
- The deploy input says what an empty value does.

## Out of scope

- Hiding the internal C++ namespaces (`ggpo_platform::`, `ggpo_diagnostics::`)
  that POSIX shared builds export: there is no visibility control yet.
- LeakSanitizer on Android (see [D4](TECH_PLAN.md#decisions)).
- The 1.1.0 version bump and release (embedder support M6).
