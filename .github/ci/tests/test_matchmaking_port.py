"""The release builds pass the public host without a port
(release-packages.yml: VW_MATCHMAKING_HOST), so every Vector War client
reaches the server on its default port. That default, the server's and the
deployed one must agree (audit pass 4, B10): a change to one alone would ship
clients that cannot reach the public server."""

import pathlib
import re
import unittest

ROOT = pathlib.Path(__file__).resolve().parents[3]


def one(path, pattern):
    text = (ROOT / path).read_text(encoding="utf-8")
    match = re.search(pattern, text, re.S)
    if not match:
        raise AssertionError(f"{path}: no match for {pattern}")
    return int(match.group(1))


class MatchmakingPort(unittest.TestCase):
    def test_client_server_and_deployment_share_the_port(self):
        ports = {
            "client": one("src/apps/vectorwar/matchmade.cpp", r"args->server_port = (\d+);"),
            "server": one("services/matchmaking/matchmaking/server.py",
                          r'"--port", type=int, default=(\d+)'),
            "terraform prod": one("infra/terraform/envs/prod/variables.tf",
                                  r'variable "server_port" \{.*?default\s*=\s*(\d+)'),
            "terraform host": one("infra/terraform/modules/host/variables.tf",
                                  r'variable "server_port" \{.*?default\s*=\s*(\d+)'),
        }
        self.assertEqual(len(set(ports.values())), 1, ports)

    def test_release_host_carries_no_port(self):
        # If it ever does, the client's default no longer matters, and this
        # test should change with it.
        text = (ROOT / ".github/workflows/release-packages.yml").read_text(encoding="utf-8")
        line = re.search(r"^  VW_MATCHMAKING_HOST: (.*)$", text, re.M).group(1)
        self.assertIn("'{0}.duckdns.org'", line)


if __name__ == "__main__":
    unittest.main()
