#!/usr/bin/env python3
"""Contract tests for transient GitHub Deployment rendezvous lifecycle."""

import unittest

import io
import urllib.error
from unittest import mock

from rendezvous import DeploymentRendezvous, GitHubTransport


class FakeTransport:
    def __init__(self):
        self.calls = []
        self.deployments = []

    def request(self, method, path, payload=None, deadline=None):
        self.calls.append((method, path, payload))
        if method == "POST" and path == "/deployments":
            deployment = dict(payload)
            deployment["id"] = len(self.deployments) + 1
            self.deployments.insert(0, deployment)
            return deployment
        if method == "GET" and path.startswith("/deployments?"):
            return list(self.deployments)
        if method == "POST" and "/statuses" in path:
            return {"state": payload["state"]}
        if method == "DELETE" and path.startswith("/deployments/"):
            return None
        raise AssertionError((method, path, payload))


class RendezvousTests(unittest.TestCase):
    def setUp(self):
        self.transport = FakeTransport()
        self.rendezvous = DeploymentRendezvous(
            self.transport, "owner/repo", "abc123", "42", "1", "linux-windows"
        )

    def test_publish_discover_retire_lifecycle(self):
        deployment_id, record = self.rendezvous.publish("100.64.0.1", 24871)
        self.assertEqual(record["control_port"], 24871)
        found_id, found = self.rendezvous.discover(deadline_seconds=0.1,
                                                   poll_seconds=0)
        self.assertEqual((found_id, found), (deployment_id, record))
        self.assertEqual(self.rendezvous.retire(deployment_id)["state"], "inactive")
        self.assertIsNone(self.rendezvous.delete(deployment_id))
        self.assertEqual(
            self.transport.calls[-1],
            ("DELETE", "/deployments/1", None),
        )

    def test_environment_is_stable_across_runs_and_attempts(self):
        # The workflow token cannot delete environments, so their number
        # must not grow with each run.
        later = DeploymentRendezvous(
            self.transport, "owner/repo", "def456", "99", "3", "linux-windows")
        self.assertEqual(self.rendezvous.environment, later.environment)
        self.assertEqual(self.rendezvous.environment, "ggpo-e2e-linux-windows")

    def test_each_scenario_has_an_isolated_deployment_environment(self):
        other = DeploymentRendezvous(
            self.transport, "owner/repo", "abc123", "42", "1",
            "windows-linux",
        )
        self.assertNotEqual(self.rendezvous.environment, other.environment)
        self.assertTrue(self.rendezvous.environment.endswith("linux-windows"))

    def test_wrong_identity_is_ignored_and_times_out(self):
        valid = {"repository": "owner/repo", "sha": "abc123",
                 "run_id": "42", "attempt": "1",
                 "session_id": "linux-windows"}
        for field, wrong in (("repository", "other/repo"), ("sha", "wrong"),
                             ("run_id", "43"), ("attempt", "2"),
                             ("session_id", "windows-linux")):
            payload = dict(valid)
            payload[field] = wrong
            self.transport.deployments = [{
                "id": 1, "environment": self.rendezvous.environment,
                "payload": payload,
            }]
            with self.subTest(field=field), self.assertRaisesRegex(
                    TimeoutError, "before deadline"):
                self.rendezvous.discover(deadline_seconds=0, poll_seconds=0)

    def test_duplicate_exact_records_fail_closed(self):
        self.rendezvous.publish("100.64.0.1", 24871)
        self.rendezvous.publish("100.64.0.2", 24871)
        with self.assertRaisesRegex(ValueError, "duplicate"):
            self.rendezvous.discover(deadline_seconds=0.1, poll_seconds=0)



class TransportRetryTests(unittest.TestCase):
    """GitHub 5xx responses: repeatable requests retry, creation does not."""

    def failing(self, codes):
        responses = iter(codes)

        def urlopen(request, timeout):
            code = next(responses)
            if code >= 400:
                raise urllib.error.HTTPError(request.full_url, code, "error", {},
                                             io.BytesIO(b"oops"))
            response = mock.MagicMock()
            response.__enter__.return_value.read.return_value = b""
            return response
        return urlopen

    def transport(self):
        self.sleeps = []
        return GitHubTransport("owner/repo", "token", sleep=self.sleeps.append)

    def test_delete_retries_a_server_error(self):
        transport = self.transport()
        with mock.patch("urllib.request.urlopen", self.failing([500, 502, 200])):
            self.assertIsNone(transport.request("DELETE", "/deployments/7"))
        self.assertEqual(self.sleeps, [1, 3])

    def test_retries_are_bounded(self):
        transport = self.transport()
        with mock.patch("urllib.request.urlopen", self.failing([500] * 4)):
            with self.assertRaisesRegex(RuntimeError, "500"):
                transport.request("GET", "/deployments?environment=x")
        self.assertEqual(self.sleeps, [1, 3, 9])

    def test_client_errors_are_not_retried(self):
        transport = self.transport()
        with mock.patch("urllib.request.urlopen", self.failing([404])):
            with self.assertRaisesRegex(RuntimeError, "404"):
                transport.request("DELETE", "/deployments/7")
        self.assertEqual(self.sleeps, [])

    def test_creating_a_deployment_is_never_retried(self):
        transport = self.transport()
        with mock.patch("urllib.request.urlopen", self.failing([500, 200])):
            with self.assertRaisesRegex(RuntimeError, "500"):
                transport.request("POST", "/deployments", {"ref": "abc"})
        self.assertEqual(self.sleeps, [])


class FakeClock:
    """Monotonic time that only moves when the code under test sleeps."""

    def __init__(self):
        self.now = 1000.0
        self.sleeps = []

    def __call__(self):
        return self.now

    def sleep(self, seconds):
        self.sleeps.append(seconds)
        self.now += seconds


class DiscoverBackoffTests(unittest.TestCase):
    """Polling backs off, so a long wait costs few calls of the shared limit."""

    def setUp(self):
        self.transport = FakeTransport()
        self.clock = FakeClock()
        self.rendezvous = DeploymentRendezvous(
            self.transport, "owner/repo", "abc123", "42", "1", "linux-windows")

    def discover(self, deadline_seconds):
        return self.rendezvous.discover(deadline_seconds=deadline_seconds,
                                        sleep=self.clock.sleep, clock=self.clock)

    def test_interval_grows_by_half_up_to_the_cap(self):
        with self.assertRaises(TimeoutError):
            self.discover(120)
        self.assertEqual(self.clock.sleeps[:7], [2, 3, 4.5, 6.75, 10.125, 15.1875, 20])
        self.assertTrue(all(s <= 20 for s in self.clock.sleeps))

    def test_a_ten_minute_wait_makes_about_forty_calls(self):
        with self.assertRaises(TimeoutError):
            self.discover(600)
        lookups = [c for c in self.transport.calls if c[0] == "GET"]
        self.assertLessEqual(len(lookups), 40)
        self.assertGreater(len(lookups), 25)

    def test_the_last_sleep_stops_at_the_deadline(self):
        with self.assertRaises(TimeoutError):
            self.discover(7)
        self.assertEqual(self.clock.sleeps, [2, 3, 2])
        self.assertEqual(self.clock.now, 1007.0)

    def test_lookups_carry_the_deadline(self):
        deadlines = []
        request = self.transport.request

        def recording(method, path, payload=None, deadline=None):
            deadlines.append(deadline)
            return request(method, path, payload)
        self.transport.request = recording
        with self.assertRaises(TimeoutError):
            self.discover(30)
        self.assertEqual(set(deadlines), {1030.0})

    def test_found_on_the_first_lookup_does_not_sleep(self):
        self.rendezvous.publish("100.64.0.1", 24871)
        _, record = self.discover(30)
        self.assertEqual(record["address"], "100.64.0.1")
        self.assertEqual(self.clock.sleeps, [])


class TransportRateLimitTests(unittest.TestCase):
    """A rate-limited request waits for the reset, within a bounded budget."""

    LIMIT_BODY = b'{"message": "API rate limit exceeded for installation."}'

    def responses(self, replies):
        replies = iter(replies)

        def urlopen(request, timeout):
            self.sent.append(request.get_method())
            code, headers, body = next(replies)
            if code >= 400:
                raise urllib.error.HTTPError(request.full_url, code, "error",
                                             headers, io.BytesIO(body))
            response = mock.MagicMock()
            response.__enter__.return_value.read.return_value = body
            return response
        return urlopen

    def transport(self, budget=300):
        self.sent = []
        self.clock = FakeClock()
        return GitHubTransport("owner/repo", "token", sleep=self.clock.sleep,
                               now=lambda: 5000, clock=self.clock,
                               rate_limit_budget=budget)

    def exhausted(self, reset):
        return (403, {"X-RateLimit-Remaining": "0", "X-RateLimit-Reset": str(reset)},
                self.LIMIT_BODY)

    def test_waits_until_the_reset_then_succeeds(self):
        transport = self.transport()
        with mock.patch("urllib.request.urlopen", self.responses(
                [self.exhausted(5120), (200, {}, b"[]")])):
            self.assertEqual(transport.request("GET", "/deployments?environment=x"), [])
        self.assertEqual(self.clock.sleeps, [121])

    def test_creating_a_deployment_waits_too(self):
        transport = self.transport()
        with mock.patch("urllib.request.urlopen", self.responses(
                [self.exhausted(5010), (201, {}, b'{"id": 9}')])):
            self.assertEqual(transport.request("POST", "/deployments", {"ref": "a"}),
                             {"id": 9})
        self.assertEqual(self.sent, ["POST", "POST"])

    def test_retry_after_is_honoured(self):
        transport = self.transport()
        with mock.patch("urllib.request.urlopen", self.responses(
                [(429, {"Retry-After": "30"}, b"slow down"), (200, {}, b"[]")])):
            transport.request("GET", "/deployments?environment=x")
        self.assertEqual(self.clock.sleeps, [30])

    def test_rate_limit_message_without_headers_waits_a_minute(self):
        transport = self.transport()
        with mock.patch("urllib.request.urlopen", self.responses(
                [(403, {}, self.LIMIT_BODY), (200, {}, b"[]")])):
            transport.request("GET", "/deployments?environment=x")
        self.assertEqual(self.clock.sleeps, [60])

    def test_a_reset_beyond_the_budget_fails_without_waiting(self):
        transport = self.transport(budget=300)
        with mock.patch("urllib.request.urlopen", self.responses(
                [self.exhausted(5000 + 1800)])):
            with self.assertRaisesRegex(RuntimeError, "beyond the 300s left"):
                transport.request("GET", "/deployments?environment=x")
        self.assertEqual(self.clock.sleeps, [])

    def test_waits_share_one_budget(self):
        transport = self.transport(budget=150)
        with mock.patch("urllib.request.urlopen", self.responses(
                [self.exhausted(5100), self.exhausted(5100)])):
            with self.assertRaisesRegex(RuntimeError, "beyond the 49s left"):
                transport.request("GET", "/deployments?environment=x")
        self.assertEqual(self.clock.sleeps, [101])

    def test_the_caller_deadline_bounds_the_wait(self):
        transport = self.transport()
        with mock.patch("urllib.request.urlopen", self.responses(
                [self.exhausted(5120)])):
            with self.assertRaisesRegex(RuntimeError, "beyond the 50s left"):
                transport.request("GET", "/deployments?environment=x",
                                  deadline=self.clock() + 50)
        self.assertEqual(self.clock.sleeps, [])

    def test_a_plain_forbidden_is_not_a_rate_limit(self):
        transport = self.transport()
        with mock.patch("urllib.request.urlopen", self.responses(
                [(403, {"X-RateLimit-Remaining": "812"}, b"Resource not accessible")])):
            with self.assertRaisesRegex(RuntimeError, "403"):
                transport.request("GET", "/deployments?environment=x")
        self.assertEqual(self.clock.sleeps, [])


if __name__ == "__main__":
    unittest.main()
