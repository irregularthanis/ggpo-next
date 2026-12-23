# PRD — Pull-request plans use the pinned server image

Status: Merged (#79, 2026-12-22)

[Technical plan](TECH_PLAN.md) · [Progress](PROGRESS.md)

## Contents

- [Motivation](#motivation)
- [Outcomes](#outcomes)
- [Out of scope](#out-of-scope)

## Motivation

The `Plan real infrastructure` job on #75 (run
[51138321885](https://github.com/irregularthanis/ggpo-next/actions/runs/51138321885),
job [157931537324](https://github.com/irregularthanis/ggpo-next/actions/runs/51138321885/job/157931537324))
reported `Plan: 1 to add, 0 to change, 1 to destroy`: the matchmaking VM
replaced, because its `user_data` changed. #75 changes nothing the server
uses, and the last eight applies on `master` (for example run
[51138314281](https://github.com/irregularthanis/ggpo-next/actions/runs/51138314281))
all reported `0 added, 0 changed, 0 destroyed`.

| Run | Image passed to Terraform | Result |
| --- | --- | --- |
| Pull-request plan | `ggpo-matchmaking@sha256:0000…0000` ([`infrastructure.yml`](../../../.github/workflows/infrastructure.yml), before this change) | VM replaced, every time |
| Apply on `master` | none, so the default pinned in [`envs/prod/variables.tf`](../../../infra/terraform/envs/prod/variables.tf) | No change unless the pin or the configuration changed |

The placeholder came in with a6dd1c2 (2026-11-16), when the apply deployed the
newest published image. cc9acfe (2026-11-17) pinned the deployed image, but
the plan kept the placeholder, so a plan no longer previews the merge.

## Outcomes

- A pull-request plan shows what merging the pull request would apply: no
  changes when the pin and the server's configuration are unchanged, and a
  replacement when they change.
- The docs describe the plan and the apply as they work.

## Out of scope

- How a new image reaches the server (still a pin bump, see the
  [Terraform README](../../../infra/terraform/README.md#updating-the-server-image)).
- The destroy path, whose placeholder is only there because the variable is
  required. (Since the pin, `container_image` has a default, so the
  placeholder was not needed; the audit pass 2 removed it, M4.)
