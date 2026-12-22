# PRD — E2E pairs wait 20 minutes for their partner

Status: Merged (#58, 2026-12-20)

[Technical plan](TECH_PLAN.md) · [Progress](PROGRESS.md)

## Contents

- [Motivation](#motivation)
- [Outcomes](#outcomes)
- [Out of scope](#out-of-scope)

## Motivation

Run 50542561667 (#45): every job queued at 21:54:44 UTC.

| Pair | Role 1 | Role 2 |
| --- | --- | --- |
| `smoke / android-android` | 21:56:20–22:06:34, "paired role did not connect within 600 seconds" | 22:07:38–22:17:49, "rendezvous deployment was not published before deadline": started 64 s after role 1 gave up |
| `smoke / android-linux` | 21:56:40–22:06:57, same | Not started by 22:40 |
| `smoke / windows-windows` | Not started by 22:40 | 22:19:59–22:30:26, same |

GitHub assigns the two roles' runners independently, and in a congested
queue they start minutes apart. The non-macOS matrix waited 10 minutes; the
macOS matrix already waited 20.

## Outcomes

- Both matrices wait 20 minutes for a partner, on both sides.
- Role jobs still end, with cleanup, within their timeout.

## Out of scope

- Pairs whose partner never starts (`android-linux`, `windows-windows` above):
  they still fail, and a re-run of the whole workflow is the remedy.
- Excusing such pairs, as is done for missing macOS runners.
