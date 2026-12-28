# PRD — Rules for agents

Status: Merged (#53, 2026-12-19)

[Technical plan](TECH_PLAN.md) · [Progress](PROGRESS.md)

## Contents

- [Motivation](#motivation)
- [Outcomes](#outcomes)
- [Out of scope](#out-of-scope)

## Motivation

Most changes here are made with coding agents. The embedder-support work
showed what slips without written rules: milestones landed with their tests
and planning docs, but without the reference documentation, which then had
to be added to every pull request afterwards.

## Outcomes

- `AGENTS.md` states four rules every change meets: a planning trio,
  documentation (tests included), appropriate tests, and an explicit ABI and
  API statement. `CLAUDE.md` imports it for Claude Code.
- Trios use diagrams, link the artifacts they rely on, and show the changes
  as before/after code.
- The parts that can be checked mechanically are tested in CI.

## Out of scope

- Adding contents lists to the trios written before these rules.
- A CI check of pull request descriptions.
