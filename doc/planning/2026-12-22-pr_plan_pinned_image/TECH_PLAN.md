# TECH_PLAN — Pull-request plans use the pinned server image

Status: Merged (#79, 2026-12-22)

[Product brief](PRD.md) · [Progress](PROGRESS.md)

## Contents

- [Verified baseline](#verified-baseline)
- [Design](#design)
- [Tests](#tests)
- [Decisions](#decisions)

## Verified baseline

- [`deploy-matchmaking.yml`](../../../.github/workflows/deploy-matchmaking.yml),
  step "Choose the server image": with an empty `container_image` input it
  exits before setting `TF_VAR_container_image`, so Terraform uses the default
  in `envs/prod/variables.tf`.
- The `apply` job in [`infrastructure.yml`](../../../.github/workflows/infrastructure.yml)
  passes no image; the `plan` job passed the all-zero digest.
- [`modules/host/main.tf`](../../../infra/terraform/modules/host/main.tf) renders
  the image into cloud-init `user_data`, and a `user_data` change forces the
  OCI instance to be replaced.
- `terraform plan` does not pull the image.

## Design

```yaml
# Before (plan job)
    with:
      action: plan
      container_image: ghcr.io/${{ github.repository_owner }}/ggpo-matchmaking@sha256:0000000000000000000000000000000000000000000000000000000000000000

# After (plan job, same as the apply job)
    with:
      action: plan
```

```mermaid
flowchart LR
    Pin["envs/prod/variables.tf<br/>pinned digest"]
    PR["PR plan"] --> Pin
    Master["master apply"] --> Pin
    Pin --> TF["Terraform<br/>user_data"]
```

| Pull request | Plan before | Plan after | Apply after merge |
| --- | --- | --- | --- |
| Leaves the pin and the server's configuration alone (#75) | VM replaced | No changes | No changes |
| Bumps the pin | VM replaced | VM replaced | VM replaced |
| Changes cloud-init or the host module | VM replaced | What Terraform will do | Same as the plan |

## Tests

| Milestone | Tests |
| --- | --- |
| M0 | New [`test_infrastructure_plan.py`](../../../.github/ci/tests/test_infrastructure_plan.py): plan and apply call the deploy workflow, pass no `container_image` and no all-zero digest, and the deploy workflow keeps the pin without an input; the pull request's own `Plan real infrastructure` job |

## Decisions

| ID | Decision | Why |
| --- | --- | --- |
| D1 | The plan uses the pin, like the apply (owner, 2026-12-22) | A plan should preview the merge |
| D2 | A standalone draft on `master` (owner, 2026-12-22) | Independent of stack #78 |
