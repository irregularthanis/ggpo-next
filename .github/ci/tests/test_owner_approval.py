"""The owner-approval check counts only the owner's latest deciding review
(CIWorkflows.md, Fork owner approval policy)."""

import json
import pathlib
import sys
import tempfile
import unittest

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1]))
import owner_approval as o  # noqa: E402

ROOT = pathlib.Path(__file__).resolve().parents[3]
OWNER = "irregularthanis"


def review(identifier, state, login=OWNER, when=None):
    return {"id": identifier, "state": state, "user": {"login": login},
            "submitted_at": when or f"2026-12-22T00:00:{identifier:02d}Z"}


class LatestDecision(unittest.TestCase):
    def test_an_approval_passes(self):
        self.assertEqual(o.latest_decision([review(1, "APPROVED")], OWNER), "APPROVED")

    def test_changes_requested_after_an_approval_fails(self):
        # Until 1.1.0 this counted as approved.
        reviews = [review(1, "APPROVED"), review(2, "CHANGES_REQUESTED")]
        self.assertEqual(o.latest_decision(reviews, OWNER), "CHANGES_REQUESTED")

    def test_a_new_approval_after_changes_requested_passes(self):
        reviews = [review(1, "CHANGES_REQUESTED"), review(2, "APPROVED")]
        self.assertEqual(o.latest_decision(reviews, OWNER), "APPROVED")

    def test_comments_do_not_decide(self):
        reviews = [review(1, "APPROVED"), review(2, "COMMENTED")]
        self.assertEqual(o.latest_decision(reviews, OWNER), "APPROVED")

    def test_a_dismissed_latest_review_fails(self):
        reviews = [review(1, "APPROVED"), review(2, "DISMISSED")]
        self.assertEqual(o.latest_decision(reviews, OWNER), "DISMISSED")

    def test_other_reviewers_do_not_count(self):
        self.assertIsNone(o.latest_decision([review(1, "APPROVED", login="someone")], OWNER))

    def test_order_comes_from_submission_not_list_position(self):
        reviews = [review(2, "CHANGES_REQUESTED"), review(1, "APPROVED")]
        self.assertEqual(o.latest_decision(reviews, OWNER), "CHANGES_REQUESTED")


class Main(unittest.TestCase):
    def run_main(self, data):
        with tempfile.NamedTemporaryFile("w", suffix=".json", delete=False) as handle:
            json.dump(data, handle)
        return o.main(["owner_approval.py", handle.name, OWNER])

    def test_paginated_slurp_output_is_read(self):
        pages = [[review(1, "APPROVED")], [review(2, "CHANGES_REQUESTED")]]
        self.assertEqual(self.run_main(pages), 1)
        self.assertEqual(self.run_main([[review(1, "APPROVED")], []]), 0)

    def test_no_review_fails(self):
        self.assertEqual(self.run_main([[]]), 1)


class Workflow(unittest.TestCase):
    def test_the_workflow_uses_this_script(self):
        text = (ROOT / ".github" / "workflows" / "owner-approval.yml").read_text(encoding="utf-8")
        self.assertIn("python3 .github/ci/owner_approval.py", text)
        self.assertNotIn('select(.user.login == "irregularthanis" and .state == "APPROVED")', text)

    def test_the_script_comes_from_the_base_commit(self):
        text = (ROOT / ".github" / "workflows" / "owner-approval.yml").read_text(encoding="utf-8")
        self.assertIn("ref: ${{ github.event.pull_request.base.sha }}", text)


if __name__ == "__main__":
    unittest.main()
