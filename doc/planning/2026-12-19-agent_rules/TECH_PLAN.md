# TECH_PLAN — Rules for agents

Status: Merged (#53, 2026-12-19)

[Product brief](PRD.md) · [Progress](PROGRESS.md)

## Contents

- [Design](#design)
- [Tests](#tests)
- [Decisions](#decisions)

## Design

| Artifact | Role |
| --- | --- |
| [`AGENTS.md`](../../../AGENTS.md) | The four rules; read by most coding agents |
| [`CLAUDE.md`](../../../CLAUDE.md) | `@AGENTS.md`, so Claude Code reads the same file |
| [`test_planning_trios.py`](../../../.github/ci/tests/test_planning_trios.py) | Checks what can be checked mechanically |
| [`Testing.md`](../../architecture/Testing.md) | Lists the test under `ci_area_rules_contract` |
| [`repository-rules.yml`](../../../.github/workflows/repository-rules.yml) | Runs `.github/ci/tests` on every pull request, without a build |
| [`affected_areas.py`](../../../.github/ci/affected_areas.py) | Only the classifier and its test run every area; other rule tests run no build |

Routing of `.github/ci/` before and after:

```python
# before: any file under .github/ci/ ran every workflow
((".github/ci/*", ".github/workflows/classify-changes.yml"), ALL),

# after: the classifier runs everything; the other rule tests need no build
((".github/ci/affected_areas.py", ".github/ci/tests/test_affected_areas.py",
  ".github/workflows/classify-changes.yml"), ALL),
((".github/ci/*",), ()),
```

What every change goes through:

```mermaid
flowchart LR
    Change([Change]) --> Trio["Planning trio<br/>new or extended"]
    Trio --> Code["Code"]
    Code --> Tests["Tests<br/>fail before,<br/>pass after"]
    Code --> Docs["Docs<br/>EN + JA guide,<br/>architecture,<br/>Testing.md"]
    Code --> ABI["ABI and API<br/>baselines +<br/>PR section"]
    Tests --> PR([Draft PR])
    Docs --> PR
    ABI --> PR
```

A trio file before and after the contents rule:

```markdown
<!-- before: doc/planning/2026-11-17-macos/PRD.md -->
# PRD — macOS support

Status: Draft

[Technical plan](TECH_PLAN.md) · [Progress](PROGRESS.md)

## Motivation
```

```markdown
<!-- after: required from 2026-12-19 on -->
# PRD — Rules for agents

Status: In review

[Technical plan](TECH_PLAN.md) · [Progress](PROGRESS.md)

## Contents

- [Motivation](#motivation)
- [Outcomes](#outcomes)

## Motivation
```

## Tests

[`test_planning_trios.py`](../../../.github/ci/tests/test_planning_trios.py),
in `ci_area_rules_contract`:

- every planning folder is `YYYY-MM-DD-topic` and holds the three files;
- trios from 2026-12-19 on start with `## Contents`, which links every
  section;
- `AGENTS.md` states the four rules and `CLAUDE.md` imports it.

## Decisions

| ID | Decision | Choice |
| --- | --- | --- |
| R1 | Trios that predate the rules have no contents list | Checked for the three files only; the contents rule starts with trios dated 2026-12-19 |
