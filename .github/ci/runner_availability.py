#!/usr/bin/env python3
"""Excuse macOS jobs that never got a runner, and nothing else.

GitHub's free macOS runners are often unavailable. A job that waits too long
for one ends with no runner, no steps, and the annotation "The job was not
acquired by Runner of type hosted even after multiple attempts". The macOS
aggregate checks use this script so that such a job does not fail them;
every other failure still does.

Excused, all on macOS labels only:
- a job that was never acquired by a runner;
- a job skipped because a job it needs was never acquired;
- in the native E2E matrix, the partner role of a pair whose other role was
  never acquired (it fails waiting for that peer);
- in the native E2E matrix, every macOS pair when the macOS build was never
  acquired. GitHub then does not expand the pair matrix: it reports one
  skipped job named "macos / ${{ matrix.fixture }} / ..." (run 50865024688),
  so the pairs come from the manifest's list instead of from job names;
- in the public multi-platform game (a single four-player match, with one
  player each on Linux, Windows, Android and macOS), the other players when the
  macOS build or the macOS player was never acquired. They either wait for
  the macOS player until their deadline or are skipped because the macOS
  build is missing, so the match did not happen and nothing was qualified
  (run 50985546439).

The decision is made by `assess`, a pure function over the run's jobs, so it
is unit-tested with recorded job data (tests/test_runner_availability.py).
"""

import argparse
import os
import pathlib
import re
import sys

# The E2E rendezvous transport retries GitHub 5xx and waits out the shared API
# rate limit, which is most likely spent exactly when this script runs: when
# the queue is congested and macOS jobs did not succeed.
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[2] / "tests" / "e2e"))
from rendezvous import GitHubTransport, _ServerError  # noqa: E402
from validate_manifest import MACOS_SCENARIOS  # noqa: E402

NOT_ACQUIRED = "was not acquired by Runner"
E2E_MACOS_JOB = re.compile(r"^macos / (?P<fixture>[\w-]+) / (?P<scenario>[\w-]+) / role \d$")

# Jobs of the public multi-platform game. Called from Infrastructure, their names
# carry the caller's prefix ("Qualify the deployed multi-platform game / ...").
GAME_JOB = re.compile(r"(?:^|/ )(?P<job>Resolve DDNS and probe the public lobby"
                      r"|Build [\w ]+ Vector War peer|Play as (?P<platform>\w+)"
                      r"|Complete public multi-platform game)$")
GAME_MACOS_JOBS = ("Build macOS Vector War peer", "Play as macos")


# Every macOS pair of the native E2E matrix, as validate_manifest expects them.
E2E_MACOS_PAIRS = ({("smoke", scenario) for scenario in MACOS_SCENARIOS} |
                   {("vectorwar", f"vectorwar-{scenario}") for scenario in MACOS_SCENARIOS})

# Pages of jobs to try. GitHub sometimes answers 502 for a whole run's jobs at
# 100 per page while smaller pages work (run 50642617324: 79 jobs, 100 always
# 502, 50 and 30 fine), so a page size that keeps failing is halved.
PAGE_SIZES = (100, 50, 25)


def never_acquired(job, run_cancelled=True):
    """True for a macOS job that GitHub could not give a runner.

    GitHub usually annotates such a job "was not acquired by Runner", but not
    always (run 50642617324: two macOS roles cancelled with no runner, no
    steps and no annotation). Without the annotation a job cancelled by a
    person looks the same, but a person cancels the whole run; so when the run
    was not cancelled (run_cancelled=False, from the workflow's job.status),
    a cancelled macOS job with no runner and no steps counts too. The default
    keeps requiring the annotation.
    """
    if not (job.get("conclusion") in ("cancelled", "failure")
            and not job.get("runner_id")
            and not job.get("steps")
            and any(label.startswith("macos") for label in job.get("labels", ()))):
        return False
    if any(NOT_ACQUIRED in message for message in job.get("annotations", ())):
        return True
    return not run_cancelled and job.get("conclusion") == "cancelled"


def assess(jobs, scope, run_cancelled=True):
    """Decide whether the non-successful jobs in scope are all excused.

    jobs: dicts with name, conclusion, runner_id, steps, labels, annotations.
    scope: "macos" (macOS compatibility: every job), "e2e" (the macOS build
    and the `macos / ...` pairs of the native E2E matrix) or "game" (the
    public multi-platform game's jobs).
    run_cancelled: False only when the workflow says the run was not
    cancelled; then an unannotated cancelled macOS job without a runner is
    excused too (see never_acquired).
    Returns (ok, excused job names, genuine failures, excused E2E pairs).
    """
    if scope == "game":
        return assess_game(jobs, run_cancelled)
    if scope == "e2e":
        jobs = [j for j in jobs
                if j["name"] == "Build native macOS peer" or E2E_MACOS_JOB.match(j["name"])]
    unavailable = {j["name"] for j in jobs if never_acquired(j, run_cancelled)}
    pairs = set()
    for name in unavailable:
        match = E2E_MACOS_JOB.match(name)
        if match:
            pairs.add((match["fixture"], match["scenario"]))
    build_unavailable = "Build native macOS peer" in unavailable or (
        scope == "macos" and bool(unavailable))
    if (scope == "e2e" and "Build native macOS peer" in unavailable
            and not any(E2E_MACOS_JOB.match(j["name"]) for j in jobs)):
        # No macOS peer was built and GitHub did not expand the pair matrix,
        # so no macOS pair could run and no job names them.
        pairs |= E2E_MACOS_PAIRS

    excused, genuine = [], []
    for job in jobs:
        conclusion = job.get("conclusion")
        if conclusion in ("success", None) and job["name"] not in unavailable:
            continue
        match = E2E_MACOS_JOB.match(job["name"])
        pair = (match["fixture"], match["scenario"]) if match else None
        if job["name"] in unavailable:
            excused.append(job["name"])
        elif conclusion == "skipped" and (build_unavailable or pair in pairs):
            excused.append(job["name"])
            if pair:
                pairs.add(pair)
        elif conclusion in ("failure", "cancelled") and pair in pairs:
            # The partner waited for a peer that never started (or hit the
            # job timeout doing so).
            excused.append(job["name"])
        elif conclusion == "skipped" and not unavailable:
            continue  # not run for another reason (e.g. a documentation change)
        else:
            genuine.append(f"{job['name']}: {conclusion}")
    return not genuine, sorted(excused), sorted(genuine), sorted(pairs)


def assess_game(jobs, run_cancelled=True):
    """The public game: one match needs all four players.

    When the macOS build or the macOS player got no runner, the match could
    not happen, so the other players' failures (waiting for the macOS player)
    and skips (no macOS build) are excused. Builds for the other platforms,
    the lobby probe and the final validation are never excused, and when the
    macOS player did get a runner every failure counts.
    """
    jobs = [j for j in jobs if GAME_JOB.search(j["name"])]
    unavailable = {j["name"] for j in jobs if never_acquired(j, run_cancelled)}
    macos_missing = any(GAME_JOB.search(name)["job"] in GAME_MACOS_JOBS for name in unavailable)
    excused, genuine = [], []
    for job in jobs:
        conclusion = job.get("conclusion")
        if conclusion in ("success", None) and job["name"] not in unavailable:
            continue
        if job["name"] in unavailable:
            excused.append(job["name"])
        elif (macos_missing and GAME_JOB.search(job["name"])["platform"]
              and conclusion in ("failure", "cancelled", "skipped")):
            excused.append(job["name"])
        elif conclusion == "skipped" and not unavailable:
            continue  # not played for another reason (e.g. optional mode, no server)
        else:
            genuine.append(f"{job['name']}: {conclusion}")
    return not genuine, sorted(excused), sorted(genuine), []


def list_jobs(transport, run_id, page_sizes=PAGE_SIZES):
    """Every job of the run (latest attempt), retrying with smaller pages on 5xx."""
    for size in page_sizes:
        jobs, page = [], 1
        try:
            while True:
                data = transport.request(
                    "GET", f"/actions/runs/{run_id}/jobs?filter=latest&per_page={size}&page={page}")
                jobs.extend(data["jobs"])
                if len(data["jobs"]) < size:
                    return jobs
                page += 1
        except _ServerError as error:
            if size == page_sizes[-1]:
                raise
            print(f"{error}; listing again with {page_sizes[page_sizes.index(size) + 1]} jobs per page",
                  flush=True)


def fetch_jobs(transport, run_id):
    """Every job of the run, with the annotations of jobs that got no runner."""
    jobs = list_jobs(transport, run_id)
    for job in jobs:
        job["annotations"] = []
        if job.get("conclusion") in ("cancelled", "failure") and not job.get("runner_id"):
            notes = transport.request("GET", f"/check-runs/{job['id']}/annotations")
            job["annotations"] = [note.get("message", "") for note in notes]
    return jobs


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--scope", choices=("macos", "e2e", "game"), required=True)
    parser.add_argument("--exclude", action="append", default=[],
                        help="job name to ignore (the calling aggregate job)")
    parser.add_argument("--pairs-out", help="write excused E2E pairs, one fixture:scenario per line")
    args = parser.parse_args(argv)
    # "false" only when the workflow passes job.status == 'cancelled' and the run was not
    # cancelled; anything else keeps the strict rule.
    run_cancelled = os.environ.get("RUN_CANCELLED", "true").strip().lower() != "false"

    transport = GitHubTransport(os.environ["GITHUB_REPOSITORY"], os.environ["GITHUB_TOKEN"],
                                os.environ.get("GITHUB_API_URL", "https://api.github.com"),
                                timeout=30)
    jobs = fetch_jobs(transport, os.environ["GITHUB_RUN_ID"])
    jobs = [j for j in jobs if j["name"] not in args.exclude]
    ok, excused, genuine, pairs = assess(jobs, args.scope, run_cancelled)
    for name in excused:
        print(f"excused (no macOS runner): {name}")
    for line in genuine:
        print(f"failed: {line}")
    if args.pairs_out:
        with open(args.pairs_out, "w", encoding="utf-8") as out:
            out.writelines(f"{fixture}:{scenario}\n" for fixture, scenario in pairs)
    if ok and excused:
        print("::warning title=macOS not qualified::GitHub gave no macOS runner to "
              f"{len(excused)} job(s); they are excused, so macOS was not tested in this run.")
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
