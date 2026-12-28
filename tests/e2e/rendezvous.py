#!/usr/bin/env python3
"""Run-scoped GitHub Deployment rendezvous for concurrent native runners."""

import json
import time
import urllib.error
import urllib.parse
import urllib.request


class GitHubTransport:
    """Minimal GitHub REST transport with bounded request timeouts."""

    # GitHub's API returns occasional 5xx. Lookups, retiring and deleting are
    # safe to repeat; creating a deployment is not (a retry could publish two
    # records), so that POST is never retried.
    RETRY_DELAYS = (1, 3, 9)

    # The workflow token shares one hourly API limit across every job in the
    # repository. A rate-limited request was rejected before GitHub acted on
    # it, so every request, creation included, may wait and try again. The
    # waits share one budget per transport, well below the role jobs' 30-minute
    # timeout, so a job still fails and cleans up when the reset is far away.
    RATE_LIMIT_BUDGET = 300
    RATE_LIMIT_FALLBACK = 60

    def __init__(self, repository, token, api_url="https://api.github.com", timeout=15,
                 sleep=time.sleep, now=time.time, clock=time.monotonic,
                 rate_limit_budget=RATE_LIMIT_BUDGET):
        self.base = f"{api_url.rstrip('/')}/repos/{repository}"
        self.token = token
        self.timeout = timeout
        self.sleep = sleep
        self.now = now
        self.clock = clock
        self.rate_limit_budget = rate_limit_budget

    @staticmethod
    def repeatable(method, path):
        return method in ("GET", "DELETE") or path.endswith("/statuses")

    def request(self, method, path, payload=None, deadline=None):
        """Send one request. ``deadline`` (on ``clock``) bounds rate-limit waits."""
        while True:
            try:
                return self._request_once(method, path, payload)
            except _RateLimited as error:
                allowed = self.rate_limit_budget
                if deadline is not None:
                    allowed = min(allowed, deadline - self.clock())
                if error.wait > allowed:
                    raise RuntimeError(
                        f"{error}; reset in {error.wait:.0f}s is beyond the "
                        f"{max(allowed, 0):.0f}s left to wait") from error
                print(f"{error}; waiting {error.wait:.0f}s for the reset", flush=True)
                self.rate_limit_budget -= error.wait
                self.sleep(error.wait)

    def _request_once(self, method, path, payload):
        delays = self.RETRY_DELAYS if self.repeatable(method, path) else ()
        for delay in delays:
            try:
                return self._send(method, path, payload)
            except _ServerError as error:
                print(f"{error}; retrying in {delay}s", flush=True)
                self.sleep(delay)
        return self._send(method, path, payload)

    def _rate_limit_wait(self, code, headers, body):
        """Seconds to wait if this error is a rate limit, else None."""
        if code not in (403, 429):
            return None
        headers = headers or {}
        retry_after = headers.get("Retry-After")
        remaining = headers.get("X-RateLimit-Remaining")
        if retry_after is None and remaining != "0" and "rate limit" not in body.lower():
            return None
        if retry_after is not None:
            return max(int(retry_after), 1)
        reset = headers.get("X-RateLimit-Reset")
        if remaining == "0" and reset is not None:
            return max(int(reset) - self.now(), 0) + 1
        return self.RATE_LIMIT_FALLBACK

    def _send(self, method, path, payload):
        data = None if payload is None else json.dumps(payload).encode("utf-8")
        request = urllib.request.Request(
            self.base + path, data=data, method=method,
            headers={
                "Accept": "application/vnd.github+json",
                "Authorization": f"Bearer {self.token}",
                "X-GitHub-Api-Version": "2022-11-28",
                "Content-Type": "application/json",
            },
        )
        try:
            with urllib.request.urlopen(request, timeout=self.timeout) as response:
                body = response.read().decode("utf-8")
                return json.loads(body) if body else None
        except urllib.error.HTTPError as error:
            body = error.read().decode("utf-8", errors="replace")
            message = f"GitHub API {method} {path} failed: {error.code} {body}"
            wait = self._rate_limit_wait(error.code, error.headers, body)
            if wait is not None:
                raise _RateLimited(message, wait) from error
            kind = _ServerError if error.code >= 500 else RuntimeError
            raise kind(message) from error


class _ServerError(RuntimeError):
    """A 5xx from GitHub: transient, so repeatable requests try again."""


class _RateLimited(RuntimeError):
    """A 403 or 429 rate limit: GitHub did not act on the request."""

    def __init__(self, message, wait):
        super().__init__(message)
        self.wait = wait


def environment_for(session_id):
    """The stable deployment environment for one scenario."""
    safe_session = "".join(
        character if character.isalnum() or character in "-_." else "-"
        for character in session_id
    )[:64]
    return f"ggpo-e2e-{safe_session}"


class DeploymentRendezvous:
    """Publish, discover, and retire one exact workflow-run endpoint record."""

    def __init__(self, transport, repository, sha, run_id, attempt, session_id):
        self.transport = transport
        self.repository = repository
        self.sha = sha
        self.run_id = str(run_id)
        self.attempt = str(attempt)
        self.session_id = session_id
        # One environment per scenario, the same in every run, so a large
        # matrix cannot hide a peer record behind unrelated scenarios and the
        # repository's environments do not grow with each run (the workflow
        # token cannot delete environments). Runs sharing an environment are
        # told apart by commit, run and attempt in the payload, and each run's
        # final job deletes its deployments (rendezvous_cleanup.py).
        self.environment = environment_for(session_id)

    def publish(self, address, control_port):
        record = {
            "repository": self.repository,
            "sha": self.sha,
            "run_id": self.run_id,
            "attempt": self.attempt,
            "session_id": self.session_id,
            "address": address,
            "control_port": int(control_port),
        }
        deployment = self.transport.request("POST", "/deployments", {
            "ref": self.sha,
            "environment": self.environment,
            "description": "GGPO native E2E rendezvous",
            "auto_merge": False,
            "required_contexts": [],
            "transient_environment": True,
            "production_environment": False,
            "payload": record,
        })
        deployment_id = deployment["id"]
        self.transport.request("POST", f"/deployments/{deployment_id}/statuses", {
            "state": "in_progress",
            "environment": self.environment,
            "description": "Endpoint available",
        })
        return deployment_id, record

    def _matching(self, deployments):
        matches = []
        for deployment in deployments:
            payload = deployment.get("payload") or {}
            expected = {
                "repository": self.repository, "sha": self.sha,
                "run_id": self.run_id, "attempt": self.attempt,
                "session_id": self.session_id,
            }
            if deployment.get("environment") == self.environment and all(
                    payload.get(key) == value for key, value in expected.items()):
                matches.append(deployment)
        if len(matches) > 1:
            raise ValueError("duplicate rendezvous deployments")
        return matches

    def discover(self, deadline_seconds=120, poll_seconds=2, max_poll_seconds=20,
                 sleep=time.sleep, clock=time.monotonic):
        """Poll for the partner's record, backing off from ``poll_seconds``.

        Each poll costs one call from the repository's shared hourly API limit,
        and a partner can wait minutes for a runner, so the interval grows by
        half each time up to ``max_poll_seconds``: a ten-minute wait makes about
        forty calls instead of three hundred.
        """
        deadline = clock() + deadline_seconds
        query = urllib.parse.urlencode({"environment": self.environment,
                                        "ref": self.sha, "per_page": 100})
        interval = poll_seconds
        while clock() < deadline:
            matches = self._matching(
                self.transport.request("GET", f"/deployments?{query}",
                                       deadline=deadline)
            )
            if matches:
                return matches[0]["id"], matches[0]["payload"]
            sleep(max(min(interval, deadline - clock()), 0))
            interval = min(interval * 1.5, max_poll_seconds)
        raise TimeoutError("rendezvous deployment was not published before deadline")

    def retire(self, deployment_id):
        return self.transport.request(
            "POST", f"/deployments/{deployment_id}/statuses",
            {"state": "inactive", "environment": self.environment,
             "description": "Endpoint retired"},
        )

    def delete(self, deployment_id):
        """Delete an inactive deployment; its environment stays (the token cannot delete environments)."""
        return self.transport.request("DELETE", f"/deployments/{deployment_id}")
