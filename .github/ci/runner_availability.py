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
  so the pairs come from the manifest's list instead of from job names.

Since 1.1.0, when the repository owner cancels a run by hand, every cancelled
macOS job is excused too, with or without a runner, and so are the partners
and skipped jobs that follow from it. GitHub marks such a run's cancelled jobs
"The run was canceled by @<login>" (run 51229108503); `cancelled()` cannot
tell, since the aggregate job starts after the cancellation. Every non-macOS
job must still have succeeded: cancelling the native E2E run while other
pairs are running still fails it.

Release packages (scope "release", since 1.1.0): the macOS SDK and macOS
Vector War jobs are excused the same two ways, never acquired or cancelled by
the owner's hand, so the tag's other packages still publish. Every other
package job must have succeeded.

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
# The whole annotation, as GitHub writes it (fullmatch since audit pass 4:
# a step could print the phrase inside a message of its own).
CANCELLED_BY = re.compile(r"The run was cancell?ed by @([A-Za-z0-9-]+)\.?")
E2E_MACOS_JOB = re.compile(r"^macos / (?P<fixture>[\w-]+) / (?P<scenario>[\w-]+) / role \d$")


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


def cancelled_by_hand(job, scope):
    """A macOS job stopped by a cancellation the owner made by hand.

    In the macOS workflow every job is a macOS job, labelled or not: after a
    cancel, the unexpanded "macOS tests (${{ matrix.runner }})" job ends
    cancelled with no labels (run 51229108503)."""
    if job.get("conclusion") != "cancelled":
        return False
    if scope == "macos":
        return True
    if not any(label.startswith("macos") for label in job.get("labels", ())):
        return False
    if scope == "release":
        return True
    return job["name"] == "Build native macOS peer" or bool(E2E_MACOS_JOB.match(job["name"]))


def cancelled_by_owner(jobs, owner):
    """True when GitHub marks a job of the run as cancelled by the owner."""
    for job in jobs:
        for message in job.get("annotations", ()):
            match = CANCELLED_BY.fullmatch(message.strip())
            if match and match.group(1).lower() == owner.lower():
                return True
    return False


def assess(jobs, scope, run_cancelled=True, waive_cancelled=False):
    """Decide whether the non-successful jobs in scope are all excused.

    jobs: dicts with name, conclusion, runner_id, steps, labels, annotations.
    scope: "macos" (macOS compatibility: every job), "e2e" (the macOS build
    and the `macos / ...` pairs of the native E2E matrix) or "release" (every
    package job; only macOS-labelled ones can be excused).
    run_cancelled: False only when the workflow says the run was not
    cancelled; then an unannotated cancelled macOS job without a runner is
    excused too (see never_acquired).
    waive_cancelled: True when the owner cancelled the run by hand; then every
    cancelled macOS job counts as excused (see cancelled_by_hand).
    Returns (ok, excused job names, genuine failures, excused E2E pairs).
    """
    if scope == "e2e":
        jobs = [j for j in jobs
                if j["name"] == "Build native macOS peer" or E2E_MACOS_JOB.match(j["name"])]
    unavailable = {j["name"] for j in jobs if never_acquired(j, run_cancelled)
                   or (waive_cancelled and cancelled_by_hand(j, scope))}
    pairs = set()
    for name in unavailable:
        match = E2E_MACOS_JOB.match(name)
        if match:
            pairs.add((match["fixture"], match["scenario"]))
    # In a release no job depends on a macOS one except the publish job,
    # which calls this script, so a skipped job there is never excused.
    build_unavailable = scope != "release" and (
        "Build native macOS peer" in unavailable or (scope == "macos" and bool(unavailable)))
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
        elif conclusion == "skipped" and not unavailable and scope != "release":
            continue  # not run for another reason (e.g. a documentation change)
        else:
            genuine.append(f"{job['name']}: {conclusion}")
    return not genuine, sorted(excused), sorted(genuine), sorted(pairs)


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
    """Every job of the run, with the annotations of jobs that got no runner
    and of every cancelled job (where GitHub names who cancelled the run)."""
    jobs = list_jobs(transport, run_id)
    for job in jobs:
        job["annotations"] = []
        if job.get("conclusion") == "cancelled" or (
                job.get("conclusion") == "failure" and not job.get("runner_id")):
            notes = transport.request("GET", f"/check-runs/{job['id']}/annotations")
            job["annotations"] = [note.get("message", "") for note in notes]
    return jobs


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--scope", choices=("macos", "e2e", "release"), required=True)
    parser.add_argument("--exclude", action="append", default=[],
                        help="job name to ignore (the calling aggregate job)")
    parser.add_argument("--pairs-out", help="write excused E2E pairs, one fixture:scenario per line")
    args = parser.parse_args(argv)
    # "false" only when the workflow passes job.status == 'cancelled' and the run was not
    # cancelled; anything else keeps the strict rule. Both workflows read it in a
    # step without always(), which GitHub skips on a cancelled run, so there it
    # is always "false".
    run_cancelled = os.environ.get("RUN_CANCELLED", "true").strip().lower() != "false"

    transport = GitHubTransport(os.environ["GITHUB_REPOSITORY"], os.environ["GITHUB_TOKEN"],
                                os.environ.get("GITHUB_API_URL", "https://api.github.com"),
                                timeout=30)
    jobs = fetch_jobs(transport, os.environ["GITHUB_RUN_ID"])
    jobs = [j for j in jobs if j["name"] not in args.exclude]
    # A cancel by hand waives the run's cancelled macOS jobs; only the owner's.
    owner = os.environ.get("GITHUB_REPOSITORY_OWNER") or os.environ["GITHUB_REPOSITORY"].split("/")[0]
    waive = cancelled_by_owner(jobs, owner)
    ok, excused, genuine, pairs = assess(jobs, args.scope, run_cancelled, waive)
    by_hand = {j["name"] for j in jobs if waive and cancelled_by_hand(j, args.scope)}
    for name in excused:
        reason = "cancelled by hand" if name in by_hand else "no macOS runner"
        print(f"excused ({reason}): {name}")
    for line in genuine:
        print(f"failed: {line}")
    if args.pairs_out:
        with open(args.pairs_out, "w", encoding="utf-8") as out:
            out.writelines(f"{fixture}:{scenario}\n" for fixture, scenario in pairs)
    if ok and excused and args.scope == "release":
        reason = "the run was cancelled by hand" if by_hand else "GitHub gave them no macOS runner"
        print("::warning title=macOS packages not built::" f"{reason}; {len(excused)} macOS "
              "package job(s) are excused, so this release has no macOS packages.")
    elif ok and by_hand:
        print("::warning title=macOS not qualified::the run was cancelled by hand; "
              f"{len(excused)} macOS job(s) are excused, so macOS was not tested in this run.")
    elif ok and excused:
        print("::warning title=macOS not qualified::GitHub gave no macOS runner to "
              f"{len(excused)} job(s); they are excused, so macOS was not tested in this run.")
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
