# TECH_PLAN — Full CI only for the stacked pull request next to merge

Status: Merged (#64, 2026-12-20)

[Product brief](PRD.md) · [Progress](PROGRESS.md)

## Contents

- [Verified baseline](#verified-baseline)
- [Design](#design)
- [Before and after](#before-and-after)
- [Tests](#tests)
- [Decisions](#decisions)

## Verified baseline

| Fact | Where |
| --- | --- |
| Every platform, macOS, NAT and Infrastructure workflow gates its jobs on `changes / classify` | [`classify-changes.yml`](../../../.github/workflows/classify-changes.yml) callers |
| The E2E matrix starts only for pull requests whose base is `master` | [`cross-platform-e2e.yml`](../../../.github/workflows/cross-platform-e2e.yml) `pull_request: branches: [master]` |
| The classifier checks out with `fetch-depth: 0`, so every `origin/*` branch is present | `classify-changes.yml` |
| A re-run reuses the original event payload, so labels must be read live | GitHub Actions re-run semantics |
| NAT traversal, the E2E matrix and Infrastructure limit their token; the others use the repository default (read) | top-level `permissions:` |

## Design

| Artifact | Change |
| --- | --- |
| [`stack_scope.py`](../../../.github/ci/stack_scope.py) (new) | `decide(base_ref, default_branch, pr, transport)`: `full` if based on the default branch, if `origin/<base>` is gone or contained in `origin/<default>`, or if labelled `ci-full`; else `stacked`; errors give `full` |
| [`classify-changes.yml`](../../../.github/workflows/classify-changes.yml) | On pull requests, asks the script before area routing; `stacked` gives `code=false` |
| NAT traversal, E2E, Infrastructure | `pull-requests: read` for the label |
| [`affected_areas.py`](../../../.github/ci/affected_areas.py) | The script routes to every area |
| Repository label `ci-full` | Created |

```mermaid
sequenceDiagram
    participant M as master
    participant S as stack sync
    participant B as bottom PR (base master)
    participant U as upper PRs (base: PR below)
    M->>S: a merge lands
    S->>B: rebase, push
    S->>U: rebase, push
    B->>B: classify: full, every workflow runs
    U->>U: classify: stacked, code=false, aggregates pass
    Note over B,M: bottom merges
    S->>U: rebase next PR; its base is merged or gone, or retargeted to master
    U->>U: classify: full
```

## Before and after

```bash
# before: every pull request went straight to area routing
if [[ -n "$AREA" && "$EVENT" = pull_request ]]; then
  code=$(python3 .github/ci/affected_areas.py --area "$AREA" --base "$BASE" --head "$GITHUB_SHA")
  ...

# after: a stacked pull request stops first
if [[ "$EVENT" = pull_request ]]; then
  scope=$(python3 .github/ci/stack_scope.py --base-ref "$BASE_REF" \
    --default-branch "$DEFAULT_BRANCH" --pr "$PR_NUMBER" || echo full)
  if [[ "$scope" = stacked ]]; then
    echo "code=false" >> "$GITHUB_OUTPUT"
    exit 0
  fi
fi
if [[ -n "$AREA" && "$EVENT" = pull_request ]]; then
  ...
```

## Tests

| Test | Cases |
| --- | --- |
| [`test_stack_scope.py`](../../../.github/ci/tests/test_stack_scope.py) | Based on master: full, no lookups; stacked: stacked with the label hint; base merged or gone: full; `ci-full`: full; API error: full; no base: full; `base_merged` on a real repository (unmerged, merged, deleted); `main` prints only the scope; classifier wiring and order; `fetch-depth: 0`; `pull-requests: read` where the token is limited |
| [`test_affected_areas.py`](../../../.github/ci/tests/test_affected_areas.py) | The script routes to every area (new case) |

## Decisions

| ID | Decision | Choice |
| --- | --- | --- |
| T1 | Which pull requests get full CI | Next to merge (base `master`, or base already merged or gone), chosen by the owner over "only when ready for review" |
| T2 | Override | `ci-full` label read live; no `labeled` trigger, since a label event would cancel a running full run of the same pull request through the concurrency group |
| T3 | Retarget race | A base branch merged into `master` or deleted counts as `master`, so the next pull request gets full CI even if stack sync pushes before GitHub retargets it |
| T4 | Errors | Fail open: full CI |
