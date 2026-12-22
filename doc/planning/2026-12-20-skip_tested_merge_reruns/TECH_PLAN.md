# TECH_PLAN — Skip master runs that repeat a tested merge

Status: Merged (#62, 2026-12-20)

[Product brief](PRD.md) · [Progress](PROGRESS.md)

## Contents

- [Verified baseline](#verified-baseline)
- [Design](#design)
- [Tests](#tests)
- [Decisions](#decisions)

## Verified baseline

- Every testing workflow calls [`classify-changes.yml`](../../../.github/workflows/classify-changes.yml),
  which answered `code=true` for every `master` push that changed more than
  documentation.
- A `pull_request` run checks out GitHub's merge of the head into the base,
  so `HEAD^{tree}` there is the tree that merging would land.
- The artifacts API filters by name across the repository, and each artifact
  carries its `workflow_run` id, `head_sha`, `repository_id` and
  `head_repository_id` (checked on artifact `macos-build` of run 50582189637).
- Infrastructure's `master` push applies Terraform and plays the public game,
  so its classifier output must stay `true` there.
- NAT traversal limits its token to `contents: read`; the others either grant
  `actions: read` or use the repository default (read).

## Design

| Artifact | Change |
| --- | --- |
| [`tested_merge.py`](../../../.github/ci/tested_merge.py) | `already_tested(transport, workflow, tree, pr_head)` and `decide(sha, workflow_ref, transport)`; prints `true` or `false`, never fails |
| [`classify-changes.yml`](../../../.github/workflows/classify-changes.yml) | Input `skip-tested-merge`; on `push` asks the script; on `pull_request` with the area affected uploads `tested-tree-<tree>` (30 days) |
| Linux, Windows, MinGW, Android, macOS, E2E, NAT workflows | `skip-tested-merge: true`; NAT adds `actions: read` |
| [`affected_areas.py`](../../../.github/ci/affected_areas.py) | The script routes to every area, like the classifier |

```mermaid
flowchart TD
    Push(["master push"]) --> Force{"manual or<br/>no base?"}
    Force -->|yes| Run(["code=true"])
    Force -->|no| Opt{"skip-tested-merge?"}
    Opt -->|no| Old["previous rule:<br/>documentation only?"]
    Opt -->|yes| Script["tested_merge.py"]
    Script --> Q{"merge commit; record of its tree;<br/>pull_request run of this workflow,<br/>this repository, head = 2nd parent,<br/>success, every job success?"}
    Q -->|yes| Skip(["code=false"])
    Q -->|"no, or error"| Old
```

The classifier before and after:

```bash
# before: a master push ran everything unless it changed only documentation
if [[ -n "$AREA" && "$EVENT" = pull_request ]]; then
  ...
fi

# after: an exact, fully tested tree skips first
if [[ "$EVENT" = push && "$SKIP_TESTED_MERGE" = true ]]; then
  tested=$(python3 .github/ci/tested_merge.py --sha "$GITHUB_SHA" || echo false)
  if [[ "$tested" = true ]]; then
    echo "code=false" >> "$GITHUB_OUTPUT"
    exit 0
  fi
fi
if [[ -n "$AREA" && "$EVENT" = pull_request ]]; then
  ...
fi
```

## Tests

| Test | Cases |
| --- | --- |
| [`test_tested_merge.py`](../../../.github/ci/tests/test_tested_merge.py) | Full green run skips; no record, older head, fork, other workflow, push run, failed/cancelled/unfinished run, a skipped or excused job each run; one qualifying record among several skips; squash commit, unreadable ref, git and API errors run; `main` prints only `true`/`false`; the classifier wiring; the seven workflows opt in with `actions: read`; Infrastructure does not |
| [`test_affected_areas.py`](../../../.github/ci/tests/test_affected_areas.py) | The script routes to every area (new case) |

## Decisions

| ID | Decision | Choice |
| --- | --- | --- |
| T1 | How to know what the pull request tested | Record the checked-out merge tree in the artifact name; compare trees, not commits, so no ancestry reasoning is needed |
| T2 | Partial pull-request runs | Any job not `success` (skipped by routing, excused macOS) runs everything on `master`, keeping the guarantee that a wrong routing rule cannot let an untested platform reach `master` |
| T3 | Which workflows opt in | The seven testing workflows; Infrastructure's push deploys and is never skipped |
| T4 | Errors | Fail open: the push runs everything; rate-limit waits capped at 60 s |
