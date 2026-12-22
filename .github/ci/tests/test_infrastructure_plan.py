"""The pull-request Terraform plan must show what merging would change.

The apply on master deploys the image pinned in
infra/terraform/envs/prod/variables.tf: it passes no container_image, so
deploy-matchmaking.yml leaves Terraform's default. Until 2026-12-22 the plan
passed a placeholder digest instead, so every pull-request plan showed the
server replaced (user_data embeds the image) even when the merge applied
nothing. Both calls must leave the image to the pin.
"""

import pathlib
import re
import unittest

WORKFLOWS = pathlib.Path(__file__).resolve().parents[2] / "workflows"
INFRASTRUCTURE = WORKFLOWS / "infrastructure.yml"
DEPLOY = WORKFLOWS / "deploy-matchmaking.yml"


def job(text, name):
    """The body of a top-level job, up to the next job."""
    match = re.search(rf"^  {re.escape(name)}:\n(.*?)(?=^  [\w-]+:\n|\Z)",
                      text, re.MULTILINE | re.DOTALL)
    if match is None:
        raise AssertionError(f"job {name} not found")
    return match.group(1)


def code(body):
    """The job without comment lines."""
    return "\n".join(line for line in body.splitlines()
                     if not line.lstrip().startswith("#"))


class InfrastructurePlan(unittest.TestCase):
    def setUp(self):
        self.text = INFRASTRUCTURE.read_text(encoding="utf-8")

    def test_plan_and_apply_call_the_deploy_workflow(self):
        for name, action in (("plan", "plan"), ("apply", "apply")):
            with self.subTest(job=name):
                body = code(job(self.text, name))
                self.assertIn("uses: ./.github/workflows/deploy-matchmaking.yml", body)
                self.assertRegex(body, rf"(?m)^\s+action: {action}\s*$")

    def test_plan_and_apply_use_the_pinned_image(self):
        for name in ("plan", "apply"):
            with self.subTest(job=name):
                body = code(job(self.text, name))
                self.assertNotIn("container_image", body)
                self.assertNotRegex(body, r"sha256:0{64}")

    def test_deploy_workflow_keeps_the_pin_without_an_input(self):
        # With no container_image input the deploy workflow sets no
        # TF_VAR_container_image, so Terraform uses the variables.tf default.
        text = DEPLOY.read_text(encoding="utf-8")
        step = text[text.index("name: Choose the server image"):]
        step = step[:step.index("- name:", 1)]
        self.assertRegex(step, r'if \[ -z "\$image" \]; then[\s\S]*?exit 0\s*\n\s*fi')
        self.assertLess(step.index("exit 0"), step.index("TF_VAR_container_image"))


if __name__ == "__main__":
    unittest.main()
