"""The deployed server's DuckDNS updater and the deploy workflow (Terraform
README, CIWorkflows.md). Until 1.1.0 the updater discarded DuckDNS's answer,
so a refused token ("KO" with HTTP 200) looked like success; the public game
played a fixed port 7100; and destroy passed an all-zero image digest."""

import os
import pathlib
import re
import subprocess
import sys
import tempfile
import textwrap
import unittest

ROOT = pathlib.Path(__file__).resolve().parents[3]
TEMPLATE = ROOT / "infra" / "terraform" / "modules" / "duckdns" / "duckdns.cloud-init.yaml.tftpl"
WORKFLOWS = ROOT / ".github" / "workflows"


def update_script():
    """The duckdns-update script as cloud-init writes it."""
    text = TEMPLATE.read_text(encoding="utf-8")
    match = re.search(r"- path: /usr/local/sbin/duckdns-update\n(?:.*\n)*?    content: \|\n"
                      r"((?:      .*\n|\n)+?)  - path:", text)
    if not match:
        raise AssertionError("the template writes no /usr/local/sbin/duckdns-update")
    # Terraform renders $${ as ${; the script uses no template sequences.
    return textwrap.dedent(match.group(1)).replace("$${", "${")


@unittest.skipIf(sys.platform == "win32", "needs sh")
class DuckDnsUpdate(unittest.TestCase):
    def run_script(self, answer, curl_status=0):
        with tempfile.TemporaryDirectory() as directory:
            folder = pathlib.Path(directory)
            script = folder / "duckdns-update"
            script.write_text(update_script(), encoding="utf-8")
            curl = folder / "curl"
            curl.write_text(f"#!/bin/sh\nprintf '%s' '{answer}'\nexit {curl_status}\n",
                            encoding="utf-8")
            curl.chmod(0o755)
            env = dict(os.environ, PATH=f"{folder}:{os.environ['PATH']}",
                       DUCKDNS_URL="https://www.duckdns.org/update?domains=x&token=t&ip=")
            return subprocess.run(["sh", str(script)], env=env, capture_output=True, text=True)

    def test_ok_passes(self):
        self.assertEqual(self.run_script("OK").returncode, 0)

    def test_ko_fails(self):
        result = self.run_script("KO")
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("DuckDNS refused the update (answer: KO)", result.stderr)

    def test_an_http_error_fails(self):
        self.assertNotEqual(self.run_script("", curl_status=22).returncode, 0)


class DeployWorkflow(unittest.TestCase):
    def test_destroy_needs_no_placeholder_image(self):
        text = (WORKFLOWS / "deploy-matchmaking.yml").read_text(encoding="utf-8")
        self.assertNotIn("sha256:" + "0" * 64, text)

    def test_ports_come_from_terraform(self):
        deploy = (WORKFLOWS / "deploy-matchmaking.yml").read_text(encoding="utf-8")
        self.assertNotIn("7101-7499/udp (default range)", deploy)
        self.assertIn('relay=$(terraform -chdir="$WORKDIR" output -raw relay_port_range)', deploy)
        self.assertIn("value: ${{ jobs.terraform.outputs.server_address }}", deploy)
        infrastructure = (WORKFLOWS / "infrastructure.yml").read_text(encoding="utf-8")
        self.assertNotIn(".duckdns.org:7100'", infrastructure)
        self.assertIn("server: ${{ needs.apply.outputs.server_address }}", infrastructure)


if __name__ == "__main__":
    unittest.main()
