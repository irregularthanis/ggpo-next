# Rules for agents working on GGPO NEXT

These rules apply to every change in this repository, made by a person or by
a coding agent. A change is not done until all four hold.

## Contents

- [1. A planning trio](#1-a-planning-trio)
- [2. Documentation](#2-documentation)
- [3. Tests](#3-tests)
- [4. ABI and API changes](#4-abi-and-api-changes)
- [Pull requests](#pull-requests)

## 1. A planning trio

Every change has a planning trio, or extends the trio it belongs to:

- A new piece of work gets `doc/planning/YYYY-MM-DD-topic/` with `PRD.md`
  (why and what), `TECH_PLAN.md` (how, tests, decisions, risks) and
  `PROGRESS.md` (milestones, tasks, evidence). Follow a recent full trio as
  the model, for example
  [`2026-12-14-embedder_support`](doc/planning/2026-12-14-embedder_support/PRD.md).
- A change that belongs to existing work adds its tasks to that trio's
  `PROGRESS.md` and updates `TECH_PLAN.md` where the design moved.
- Each file starts with its title, status and links to the other two, then
  `## Contents` with links to every section, before any other section.
  Trios dated before 2026-12-19 predate this rule and are not checked for it.
- `PROGRESS.md` ticks each task as it lands and adds an evidence row: what was
  run, on which platforms, the result, and CI run links.
- Decisions that change scope, compatibility or coverage are the owner's.
  Record them in the Decisions tables with a recommendation; do not decide
  them alone.

How to write a trio:

- **Diagrams whenever possible.** Show flows, state machines, packet
  exchanges, dependencies and milestone order as Mermaid diagrams
  (` ```mermaid `), which GitHub renders.
- **Referenced artifacts over prose.** Link the file and line, function, test,
  workflow, commit, pull request or CI run that backs a statement, and put
  comparisons in tables. A sentence that names no artifact should be rare.
- **Code examples for the changes, before and after when possible.** Show the
  API call, struct, packet layout or configuration as it is and as it will
  be, in fenced code blocks, so a reviewer sees the change without opening
  the diff.

## 2. Documentation

Every change is reflected in the documentation in the same pull request,
tests included. Update the documents the change touches:

| Change | Documents |
| --- | --- |
| Public API: functions, types, constants, error codes | [`API.md`](doc/architecture/API.md); the Developer Guide's programming guide if it changes how a game integrates GGPO |
| Wire format or protocol behavior | [`Networking.md`](doc/architecture/Networking.md) |
| Rollback, SyncTest, synchronization | [`Synchronization.md`](doc/architecture/Synchronization.md) |
| Platform adapters | [`Portability.md`](doc/architecture/Portability.md) |
| Build options, packaging, releases | [`Build.md`](doc/architecture/Build.md) and the Developer Guide's install sections |
| CI workflows | [`CIWorkflows.md`](doc/architecture/CIWorkflows.md) |
| Tests: new, changed, or a contract's expectation | [`Testing.md`](doc/architecture/Testing.md): the registered-tests tables and the section for that kind of test |
| Vector War, matchmaking | [`VectorWar.md`](doc/architecture/VectorWar.md), [`Matchmaking.md`](doc/architecture/Matchmaking.md) |
| Anything a game developer notices | The [Developer Guide](doc/DeveloperGuide.md) and, for features, the [README](README.md) |

- The Developer Guide and the README exist in English and Japanese
  (`*.ja.md`); change both together. Other documents are English only.
- Every document starts with a linked table of contents. Add new sections to
  it. The Japanese Developer Guide keeps English anchors through
  `<a id="...">` before each heading.
- Mark new or changed behavior with the release it arrives in ("since 1.1.0")
  and say what earlier versions did.
- Check what you write against the code at that commit, and check that new
  links and anchors resolve.

## 3. Tests

Every change has tests that prove it:

- A behavior change or fix has a test that fails without it and passes with
  it. Record that in `PROGRESS.md`.
- Add tests; never replace them. Do not weaken, delete or repurpose existing
  assertions. Review the diff for removed checks.
- Pick the right level: shared logic on the fake platform
  ([`tests/platform/fake`](tests/platform/fake)), real sockets in the native
  tests, two-process behavior in the smoke and embedder contracts
  ([`tests/smoke`](tests/smoke)), packaging in the release checks.
- Register every test in [`tests/CMakeLists.txt`](tests/CMakeLists.txt).
  Contracts also require an explicit pass line (`PASS_REGULAR_EXPRESSION`),
  so a pass is never inferred from an exit status alone (before 1.1.0 a
  failed `ASSERT` exited with status 0; it now exits with `EXIT_FAILURE`).
  With a pass line set, CTest ignores the exit status, so a test that must
  also check it runs through
  [`assertion_process.py`](tests/contract/assertion_process.py). Add new test
  executables to `GGPO_PORTABLE_TEST_TARGETS`.
- New paths must be covered by the CI area rules in
  [`affected_areas.py`](.github/ci/affected_areas.py), so the right workflows
  run. Checks that need no build go in [`.github/ci/tests`](.github/ci/tests),
  which the `Repository rules` workflow runs on every pull request. It is not
  a required check, so don't merge while it is red: every later code pull
  request would fail `ci_area_rules_contract`, which runs the same tests.
- Documentation-only changes need no test beyond what can be checked
  mechanically (links, anchors, the trio structure).

## 4. ABI and API changes

Every change states its effect on the ABI and the API, even when there is
none:

- The pull request has an "ABI and API" section: "None", or each export,
  type, struct layout, enum value, constant, wire message and existing-call
  behavior that changed.
- Update the baselines in the same change:
  [`tests/baseline/linux/exports.txt`](tests/baseline/linux/exports.txt),
  [`exports-x64.txt`](tests/baseline/windows/exports-x64.txt),
  [`exports-x86.txt`](tests/baseline/windows/exports-x86.txt), and the
  records in [`public_layout.cpp`](tests/baseline/windows/public_layout.cpp).
  The existing packet layout record must stay identical; new messages get
  their own tests.
- The frozen Windows gate accepts additions only. Removing or changing an
  export, layout or packet is an ABI break: it needs an explicit decision
  from the owner, a release note and an upgrade entry in the Developer Guide.
- Test programs that the frozen gate runs against the baseline DLL (the plain
  peer smoke) must call only the original API.
- 1.0.0 is the last version with parity with the original GGPO; later
  versions may change behavior. Every such change appears in the Developer
  Guide's upgrade section for its release.
- Wire changes must be opt-in, or understood by older peers. Say which, and
  how mixed versions behave.

## Pull requests

- Open pull requests as drafts. Split large work into a stack of pull
  requests (`gh stack`), one milestone each, starting with the planning trio.
- A stacked pull request's required checks fail on purpose (nothing is
  tested). Once the one below merges, retarget it to `master` at once, then
  close and reopen it (or push) so full CI runs: a retarget alone starts no
  workflow.
- The description covers what changed, the tests and their results, the
  documents updated, and the ABI and API section.
- Never merge without the owner's explicit instruction for that pull request.
