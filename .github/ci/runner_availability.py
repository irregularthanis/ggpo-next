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
  never acquired (it fails waiting for that peer).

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
from rendezvous import GitHubTransport  # noqa: E402

NOT_ACQUIRED = "was not acquired by Runner"
E2E_MACOS_JOB = re.compile(r"^macos / (?P<fixture>[\w-]+) / (?P<scenario>[\w-]+) / role \d$")


def never_acquired(job):
    """True for a macOS job that GitHub could not give a runner."""
    return (job.get("conclusion") in ("cancelled", "failure")
            and not job.get("runner_id")
            and not job.get("steps")
            and any(label.startswith("macos") for label in job.get("labels", ()))
            and any(NOT_ACQUIRED in message for message in job.get("annotations", ())))


def assess(jobs, scope):
    """Decide whether the non-successful jobs in scope are all excused.

    jobs: dicts with name, conclusion, runner_id, steps, labels, annotations.
    scope: "macos" (macOS compatibility: every job) or "e2e" (the macOS build
    and the `macos / ...` pairs of the native E2E matrix).
    Returns (ok, excused job names, genuine failures, excused E2E pairs).
    """
    if scope == "e2e":
        jobs = [j for j in jobs
                if j["name"] == "Build native macOS peer" or E2E_MACOS_JOB.match(j["name"])]
    unavailable = {j["name"] for j in jobs if never_acquired(j)}
    pairs = set()
    for name in unavailable:
        match = E2E_MACOS_JOB.match(name)
        if match:
            pairs.add((match["fixture"], match["scenario"]))
    build_unavailable = "Build native macOS peer" in unavailable or (
        scope == "macos" and bool(unavailable))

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


def fetch_jobs(transport, run_id):
    """Every job of the run, with the annotations of jobs that got no runner."""
    jobs, page = [], 1
    while True:
        data = transport.request(
            "GET", f"/actions/runs/{run_id}/jobs?filter=latest&per_page=100&page={page}")
        jobs.extend(data["jobs"])
        if len(data["jobs"]) < 100:
            break
        page += 1
    for job in jobs:
        job["annotations"] = []
        if job.get("conclusion") in ("cancelled", "failure") and not job.get("runner_id"):
            notes = transport.request("GET", f"/check-runs/{job['id']}/annotations")
            job["annotations"] = [note.get("message", "") for note in notes]
    return jobs


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--scope", choices=("macos", "e2e"), required=True)
    parser.add_argument("--exclude", action="append", default=[],
                        help="job name to ignore (the calling aggregate job)")
    parser.add_argument("--pairs-out", help="write excused E2E pairs, one fixture:scenario per line")
    args = parser.parse_args(argv)

    transport = GitHubTransport(os.environ["GITHUB_REPOSITORY"], os.environ["GITHUB_TOKEN"],
                                os.environ.get("GITHUB_API_URL", "https://api.github.com"),
                                timeout=30)
    jobs = fetch_jobs(transport, os.environ["GITHUB_RUN_ID"])
    jobs = [j for j in jobs if j["name"] not in args.exclude]
    ok, excused, genuine, pairs = assess(jobs, args.scope)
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
