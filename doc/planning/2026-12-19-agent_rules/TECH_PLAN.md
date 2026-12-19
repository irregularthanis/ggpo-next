# TECH_PLAN — Rules for agents

Status: In review

[Product brief](PRD.md) · [Progress](PROGRESS.md)

## Contents

- [Design](#design)
- [Tests](#tests)
- [Decisions](#decisions)

## Design

- [`AGENTS.md`](../../../AGENTS.md) at the repository root, read by most
  coding agents; [`CLAUDE.md`](../../../CLAUDE.md) imports it (`@AGENTS.md`).
- The documentation rule maps each kind of change to the documents it must
  update, and keeps the English and Japanese Developer Guide and README
  together.
- The ABI rule names the baselines to update and the frozen Windows gate's
  additions-only contract.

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
