# Confirmed inputs for late viewers

Status: Draft · [TECH_PLAN](TECH_PLAN.md) · [PROGRESS](PROGRESS.md)

## Contents

- [Problem](#problem)
- [Acceptance](#acceptance)
- [Decisions](#decisions)

## Problem

[Issue #60](https://github.com/irregularthanis/ggpo-next/issues/60) asks for late
spectators. [AddSpectator](../../../src/lib/ggpo/backends/p2p.cpp) rejects new native
endpoints after synchronization. Removing that check cannot reconstruct earlier state.

## Acceptance

- Keep existing applications, spectator endpoints and packets compatible.
- Expose confirmed input frames in order on one peer, even under rollback.
- Let applications pair a portable, versioned snapshot with subsequent inputs.
- Keep slow readers outside prediction, ACKs and history retention.
- Exercise delayed readers in a [standalone contract](../../../tests/smoke/confirmed_input.cpp).

## Decisions

| Question | Recommendation | Decision |
| --- | --- | --- |
| Scope of #60 | Land the optional producer first. Leave snapshot format, admission and transport to applications. | Maintainer review |
| Release | Additive change after 1.0.0, version to be assigned. | Maintainer review |
