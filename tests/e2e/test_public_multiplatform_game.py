"""Focused contracts for the public multi-platform game coordinator."""

import json
import tempfile
import unittest
from pathlib import Path

from . import public_multiplatform_game as game
from .public_multiplatform_game import PLATFORMS, split_server, validate_reports


class PublicMultiplatformGameTest(unittest.TestCase):
    def test_peer_runs_directly_without_a_launcher(self):
        command = game.peer_command("peer/vw", "mm.example:7100", 3, "LOBBY1", "out/r.json")
        self.assertTrue(command[0].endswith("vw"))
        self.assertEqual(command[1:6], ["--matchmaking", "mm.example:7100", "3", "LOBBY1", "180"])
        self.assertEqual(command[-1], "--relay-only")

    def test_android_peer_runs_through_the_launcher_with_absolute_paths(self):
        command = game.peer_command("peer/vw", "mm.example:7100", 3, "LOBBY1", "out/r.json",
                                    launcher="/w/tests/android/run_on_device.py")
        self.assertEqual(command[:2], [game.sys.executable, "/w/tests/android/run_on_device.py"])
        # The launcher maps absolute paths to the device and pulls them back.
        self.assertTrue(game.Path(command[2]).is_absolute())
        self.assertTrue(game.Path(command[8]).is_absolute())

    def test_server_requires_host_and_port(self):
        self.assertEqual(split_server("vectorwars-demo.duckdns.org:7100"),
                         ("vectorwars-demo.duckdns.org", 7100))
        for invalid in ("", "host", "host:no", "host:0", "host:65536"):
            with self.subTest(invalid=invalid), self.assertRaises(ValueError):
                split_server(invalid)

    def test_configured_platform_manifest_requires_convergence_and_relay(self):
        self.assertEqual(PLATFORMS, ("linux", "windows", "android", "macos"))
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            for player, platform in enumerate(PLATFORMS, start=1):
                peer = root / platform
                peer.mkdir()
                (peer / "metadata.json").write_text(json.dumps({
                    "platform": platform, "exit_code": 0,
                    "routes": ["relay"] * (len(PLATFORMS) - 1), "server": "host:7100",
                    "lobby": "TEST",
                }), encoding="utf-8")
                (peer / "result.json").write_text(json.dumps({
                    "player": player, "frame": 180, "checksum": 1234,
                    "running_events": 1, "replay_frames": 1 if player == 2 else 0,
                }), encoding="utf-8")
            manifest = validate_reports(root)
            self.assertEqual(manifest["result"], "pass")
            self.assertEqual(manifest["transport"], "forced-relay")

            result = root / "android" / "result.json"
            broken = json.loads(result.read_text(encoding="utf-8"))
            broken["checksum"] = 9999
            result.write_text(json.dumps(broken), encoding="utf-8")
            with self.assertRaisesRegex(ValueError, "diverged"):
                validate_reports(root)


    def test_every_platform_shares_one_wait(self):
        # Until 1.1.0 each platform got 600 s in turn: up to 40 minutes
        # against the 25-minute job.
        now = [0.0]
        waits = []

        class Late:
            def __init__(self, name):
                self.name = name

            def discover(self, deadline_seconds):
                waits.append(deadline_seconds)
                now[0] += deadline_seconds  # each partner arrives at the deadline

        game.wait_for_platforms(Late, wait=600, clock=lambda: now[0])
        self.assertEqual(len(waits), len(PLATFORMS))
        self.assertLessEqual(now[0], 600 + len(PLATFORMS))

    def test_rendezvous_environments_do_not_grow_with_each_run(self):
        # Until 1.1.0 the session (and so the environment) held the lobby,
        # a hash of the run: four new environments per run.
        from .rendezvous import environment_for
        names = {environment_for(game.session_for(p)) for p in PLATFORMS}
        self.assertEqual(len(names), len(PLATFORMS))
        for platform in PLATFORMS:
            self.assertEqual(game.session_for(platform), f"public-game-{platform}")
        found = []

        class Record:
            def __init__(self, session_id):
                found.append(session_id)

            def discover(self, deadline_seconds):
                pass

        game.wait_for_platforms(Record)
        self.assertEqual(found, [f"public-game-{p}" for p in PLATFORMS])


if __name__ == "__main__":
    unittest.main()
