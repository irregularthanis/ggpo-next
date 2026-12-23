#!/usr/bin/env python3
"""Decide whether the fork owner's review approves a pull request.

Only the owner's latest deciding review counts: an approval, a request for
changes, or a dismissed review (GitHub turns a dismissed review's state into
DISMISSED). Comments do not decide. Until 1.1.0 the check counted any
approval the owner had ever given, so an approval followed by "changes
requested" still passed. An approval stays valid after later pushes.

Usage: owner_approval.py REVIEWS_JSON OWNER, where REVIEWS_JSON is the output
of `gh api --paginate --slurp repos/OWNER/REPO/pulls/N/reviews` (a list of
pages) or a flat list of reviews. Exits 0 when approved, 1 otherwise.
"""

import json
import sys

DECIDING = ("APPROVED", "CHANGES_REQUESTED", "DISMISSED")


def flatten(data):
    if data and all(isinstance(page, list) for page in data):
        return [review for page in data for review in page]
    return list(data)


def latest_decision(reviews, owner):
    """The owner's latest deciding review state, or None."""
    deciding = [r for r in reviews
                if (r.get("user") or {}).get("login") == owner and r.get("state") in DECIDING]
    if not deciding:
        return None
    # Review ids grow with submission; submitted_at breaks no tie the id would.
    return max(deciding, key=lambda r: (r.get("submitted_at") or "", r.get("id") or 0))["state"]


def main(argv):
    if len(argv) != 3:
        print(__doc__.strip().splitlines()[-3], file=sys.stderr)
        return 2
    with open(argv[1], encoding="utf-8") as handle:
        reviews = flatten(json.load(handle))
    owner = argv[2]
    state = latest_decision(reviews, owner)
    if state == "APPROVED":
        print(f"Active approval from {owner} found.")
        return 0
    detail = "no review" if state is None else f"latest review is {state}"
    print(f"Pull requests by other accounts require an active approval from {owner} "
          f"({detail}).", file=sys.stderr)
    return 1


if __name__ == "__main__":
    sys.exit(main(sys.argv))
