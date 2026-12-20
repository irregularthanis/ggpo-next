#!/usr/bin/env python3
"""Tell whether a master merge commit's exact tree already passed on its pull request.

A pull request's checks test GitHub's merge of its head into the base branch.
When that merged tree is the one that landed on master, running the same
workflow again on the push proves nothing new. Since the master ruleset does
not require a branch to be up to date, that is often but not always the case:
when master moved after the last pull-request run, the trees differ and the
push run is the only test of the code that landed.

Each opted-in workflow's `changes / classify` job, on a pull request whose
area is affected, uploads a one-line artifact named `tested-tree-<tree>` for
the tree it tested. On the master push this script looks for that artifact and
answers "true" (already tested, skip) only if all of these hold:

- the pushed commit is a merge commit, and the artifact's run tested its
  second parent (the pull request's head as merged);
- the artifact's name is the pushed commit's tree, byte for byte;
- the run is a `pull_request` run of the same workflow file, from this
  repository (not a fork), that concluded `success`;
- every job of that run succeeded (a job skipped because the area was not
  affected, or a macOS job excused for want of a runner, means that run did
  not test everything, so the push runs).

Anything else, an API or git error included, answers "false": run everything.
The decision is `already_tested`, a function over API responses, so it is
unit-tested with recorded shapes (tests/test_tested_merge.py). A rate-limited
API waits at most a minute before answering "false", so the push is never held
up for long.
"""

import argparse
import os
import pathlib
import re
import subprocess
import sys

# The E2E transport retries GitHub 5xx and waits out the shared API rate limit.
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[2] / "tests" / "e2e"))
from rendezvous import GitHubTransport  # noqa: E402

ARTIFACT_PREFIX = "tested-tree-"
WORKFLOW_REF = re.compile(r"^[^/]+/[^/]+/(?P<path>\.github/workflows/[^@]+)@")


def workflow_path(workflow_ref):
    """`.github/workflows/x.yml` from GITHUB_WORKFLOW_REF, or None."""
    match = WORKFLOW_REF.match(workflow_ref or "")
    return match.group("path") if match else None


def already_tested(transport, workflow, tree, pr_head):
    """(True, run URL) if a qualifying pull-request run tested this tree, else (False, reason)."""
    artifacts = transport.request(
        "GET", f"/actions/artifacts?name={ARTIFACT_PREFIX}{tree}&per_page=100")["artifacts"]
    if not artifacts:
        return False, f"no pull-request run recorded tree {tree}"
    reasons = []
    for artifact in artifacts:
        source = artifact.get("workflow_run") or {}
        run_id = source.get("id")
        if source.get("head_sha") != pr_head:
            reasons.append(f"run {run_id} tested head {source.get('head_sha')}, not {pr_head}")
            continue
        if source.get("head_repository_id") != source.get("repository_id"):
            reasons.append(f"run {run_id} is from a fork")
            continue
        run = transport.request("GET", f"/actions/runs/{run_id}")
        if run.get("path") != workflow or run.get("event") != "pull_request":
            reasons.append(f"run {run_id} is {run.get('event')} {run.get('path')}")
            continue
        if run.get("conclusion") != "success":
            reasons.append(f"run {run_id} concluded {run.get('conclusion')}")
            continue
        jobs = _jobs(transport, run_id)
        partial = [f"{j['name']}: {j.get('conclusion')}" for j in jobs
                   if j.get("conclusion") != "success"]
        if not jobs or partial:
            reasons.append(f"run {run_id} did not run everything ({'; '.join(partial) or 'no jobs'})")
            continue
        return True, run.get("html_url", f"run {run_id}")
    return False, "; ".join(reasons)


def _jobs(transport, run_id):
    jobs, page = [], 1
    while True:
        data = transport.request(
            "GET", f"/actions/runs/{run_id}/jobs?filter=latest&per_page=100&page={page}")
        jobs.extend(data["jobs"])
        if len(data["jobs"]) < 100:
            return jobs
        page += 1


def _git(*args):
    return subprocess.run(["git", *args], check=True, capture_output=True,
                          text=True).stdout.strip()


def decide(sha, workflow_ref, transport, git=_git):
    """(answer, message) for the pushed commit `sha`; never raises."""
    try:
        workflow = workflow_path(workflow_ref)
        if not workflow:
            return False, f"cannot read the workflow path from {workflow_ref!r}"
        parents = git("rev-list", "--parents", "-n", "1", sha).split()[1:]
        if len(parents) != 2:
            return False, f"{sha} has {len(parents)} parent(s), not a pull-request merge commit"
        tree = git("rev-parse", f"{sha}^{{tree}}")
        return already_tested(transport, workflow, tree, parents[1])
    except Exception as error:  # noqa: BLE001 - any doubt runs everything
        return False, f"could not check ({type(error).__name__}: {error})"


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--sha", required=True, help="the pushed master commit")
    args = parser.parse_args(argv)
    transport = GitHubTransport(os.environ["GITHUB_REPOSITORY"], os.environ["GITHUB_TOKEN"],
                                os.environ.get("GITHUB_API_URL", "https://api.github.com"),
                                timeout=30, rate_limit_budget=60)
    tested, message = decide(args.sha, os.environ.get("GITHUB_WORKFLOW_REF"), transport)
    if tested:
        note = f"This exact tree already passed every job of {message}; skipped on master."
    else:
        note = f"Running everything on master: {message}."
    print(note, file=sys.stderr)
    summary = os.environ.get("GITHUB_STEP_SUMMARY")
    if summary:
        with open(summary, "a", encoding="utf-8") as out:
            out.write(note + "\n")
    print("true" if tested else "false")
    return 0


if __name__ == "__main__":
    sys.exit(main())
