# TECH_PLAN — Public game: excuse a missing macOS runner

Status: In review

[Product brief](PRD.md) · [Progress](PROGRESS.md)

## Contents

- [Verified baseline](#verified-baseline)
- [Design](#design)
- [Before and after](#before-and-after)
- [Tests](#tests)
- [Risks](#risks)
- [Decisions](#decisions)

## Verified baseline

| Fact | Where |
| --- | --- |
| "Play as macos": cancelled, `runner_id` 0, 0 steps, "not acquired" annotation; the three other players failed after about 12 minutes | Run 50985546439 attempt 1, jobs API and check-runs API |
| The game's final job requires `BUILD_MACOS` and `PLAY` (the whole matrix) to be `success` | [`public-multiplatform-game.yml`](../../../.github/workflows/public-multiplatform-game.yml) `final-report` |
| Infrastructure requires `needs.public-game.result == success`. A called workflow's result is `failure` when any of its jobs failed, so excusing inside the game alone would not be enough | [`infrastructure.yml`](../../../.github/workflows/infrastructure.yml) `final-report` |
| Called from Infrastructure, the game's job names carry the prefix "Qualify the deployed multi-platform game / "; dispatched alone, they do not | Jobs API, run 50985546439 |
| A called workflow's permissions are capped by the calling job's | GitHub Actions `workflow_call` |

## Design

| Artifact | Change |
| --- | --- |
| [`runner_availability.py`](../../../.github/ci/runner_availability.py) | `--scope game` and `assess_game`: reads only the game's jobs (`GAME_JOB`, with or without the caller prefix). If the macOS build or "Play as macos" was never acquired, it and the other "Play as" jobs that failed, were cancelled or were skipped are excused. Everything else that did not succeed fails |
| [`public-multiplatform-game.yml`](../../../.github/workflows/public-multiplatform-game.yml) | `checks: read`. The final job still requires the preflight and the Linux, Windows and Android builds; if the macOS build or the players did not succeed, it runs the script and, when the script passes, writes "Public multi-platform game not played" and skips validation |
| [`infrastructure.yml`](../../../.github/workflows/infrastructure.yml) | The game call gets `checks: read`. "Complete infrastructure checks" checks out `.github/ci` and `tests/e2e`, gets `actions: read` and `checks: read`, and on a push runs the script when the game's result is not `success` |
| [CI workflows](../../architecture/CIWorkflows.md#missing-macos-runners), [Testing](../../architecture/Testing.md#public-multi-platform-game) | The new excuse row and its limits |

```mermaid
flowchart TD
    G{"macOS build and<br/>all players succeeded?"} -->|yes| V["Validate the match"]
    G -->|no| S["runner_availability.py<br/>--scope game"]
    S --> Q{"macOS build or player<br/>never acquired, and every<br/>other failure a player?"}
    Q -->|yes| W(["Pass: not played,<br/>macOS not qualified"])
    Q -->|no| F(["Fail"])
    V --> P(["Pass"])
```

## Before and after

```bash
# before (public-multiplatform-game.yml, final job)
test "$BUILD_MACOS" = success
test "$PLAY" = success
python tests/e2e/public_multiplatform_game.py validate ...

# after
if test "$BUILD_MACOS" != success || test "$PLAY" != success; then
  python3 .github/ci/runner_availability.py --scope game
  echo "### Public multi-platform game not played" >> "$GITHUB_STEP_SUMMARY"
  exit 0
fi
python tests/e2e/public_multiplatform_game.py validate ...
```

```bash
# before (infrastructure.yml, Complete infrastructure checks, push)
test "$PUBLIC_GAME" = success

# after
if test "$PUBLIC_GAME" != success; then
  python3 .github/ci/runner_availability.py --scope game
fi
```

## Tests

| Test | Cases |
| --- | --- |
| [`test_runner_availability.py`](../../../.github/ci/tests/test_runner_availability.py) `PublicGame` | New, from run 50985546439: the missing macOS player excuses all four players; the same without the caller prefix; a macOS player that ran and failed still fails; a macOS build without a runner excuses the skipped players; another platform's failed build and a failed validation are never excused; the running final job is ignored; jobs outside the game are not read; a game skipped for another reason passes with nothing excused; an unannotated cancellation follows the run state; `main` accepts `--scope game` and prints the warning |
| Same file, `PublicGameWorkflows` | New: both final jobs run the script with `RUN_CANCELLED` and `checks: read`; the game still requires the other builds and validates the match after the check; Infrastructure checks out the transport. Existing cases unchanged |

## Risks

| Risk | Handling |
| --- | --- |
| When macOS is missing, another player's own failure is hidden too | Accepted, as for E2E partners (#68): the match did not happen, so nothing was qualified, and the run says so |
| Unlike the other scopes, jobs on Linux and Windows runners can be excused | Only "Play as" jobs, and only while the macOS build or the macOS player was never acquired |

## Decisions

| ID | Decision | Choice |
| --- | --- | --- |
| T1 | How Infrastructure learns the verdict | It runs the same script itself, like the other aggregates, rather than reading an output of the called workflow, which is untested when the called workflow fails |
| T2 | Which failures of other players are excused | Any failure, cancellation or skip, as for E2E partners; builds, probe and validation never |
