#!/usr/bin/env python3
"""Decide whether a pull request gets full CI or only the cheap checks.

Pull requests in a stack (gh stack) are based on the branch of the pull
request below them, not on master. Each merge to master makes stack sync
rebase every branch of the stack, so every pull request re-ran every workflow
although only the bottom one can merge next, and the upper ones are rebased
and tested again after each lower merge anyway.

A pull request gets "full" CI when any of these holds:
- its base is the default branch (it is next to merge);
- its base branch was already merged into the default branch, or is gone
  (the pull request below has just merged and GitHub has not retargeted this
  one yet);
- it carries the `ci-full` label (read live, so a re-run after adding the
  label tests everything).

Otherwise it is "stacked": the classifier reports `code=false` and the
platform workflows skip their jobs, while their aggregate checks still report.
Anything that cannot be checked counts as "full".
"""

import argparse
import os
import pathlib
import subprocess
import sys

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[2] / "tests" / "e2e"))
from rendezvous import GitHubTransport  # noqa: E402

FULL_LABEL = "ci-full"


def _git(*args):
    return subprocess.run(["git", *args], capture_output=True, text=True)


def base_merged(base_ref, default_branch, git=_git):
    """True if origin/<base> is gone or already contained in origin/<default>."""
    if git("rev-parse", "--verify", "--quiet", f"refs/remotes/origin/{base_ref}").returncode != 0:
        return True
    return git("merge-base", "--is-ancestor", f"refs/remotes/origin/{base_ref}",
               f"refs/remotes/origin/{default_branch}").returncode == 0


def has_full_label(transport, pr_number):
    labels = transport.request("GET", f"/issues/{pr_number}/labels?per_page=100")
    return any(label.get("name") == FULL_LABEL for label in labels)


def decide(base_ref, default_branch, pr_number, transport, git=_git):
    """("full" | "stacked", reason); never raises."""
    if not base_ref or base_ref == default_branch:
        return "full", f"based on {default_branch or 'the default branch'}"
    try:
        if base_merged(base_ref, default_branch, git):
            return "full", f"base {base_ref} is already merged into {default_branch} or gone"
        if has_full_label(transport, pr_number):
            return "full", f"labelled {FULL_LABEL}"
    except Exception as error:  # noqa: BLE001 - any doubt tests everything
        return "full", f"could not check ({type(error).__name__}: {error})"
    return "stacked", (f"stacked on {base_ref}, not next to merge into {default_branch}; "
                       f"add the {FULL_LABEL} label and re-run to test it fully")


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--base-ref", required=True)
    parser.add_argument("--default-branch", required=True)
    parser.add_argument("--pr", required=True)
    args = parser.parse_args(argv)
    transport = GitHubTransport(os.environ["GITHUB_REPOSITORY"], os.environ["GITHUB_TOKEN"],
                                os.environ.get("GITHUB_API_URL", "https://api.github.com"),
                                timeout=30, rate_limit_budget=60)
    scope, reason = decide(args.base_ref, args.default_branch, args.pr, transport)
    note = ("Full CI: " if scope == "full" else "Skipped (cheap checks only): ") + reason + "."
    print(note, file=sys.stderr)
    summary = os.environ.get("GITHUB_STEP_SUMMARY")
    if summary:
        with open(summary, "a", encoding="utf-8") as out:
            out.write(note + "\n")
    print(scope)
    return 0


if __name__ == "__main__":
    sys.exit(main())
