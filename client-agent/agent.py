"""Client agent daemon: register, long-poll for commands, run iPerf3, submit.

Stdlib only, so it runs on a stock Raspberry Pi OS / Debian install with
nothing beyond iperf3 itself. Configuration comes from the environment:

    COLLECTOR_URL   e.g. http://iperfserver.local:8090
    AGENT_NAME      this device's identity, e.g. living-room
    PAIR_TOKEN      the hub's shared pairing token
"""

import json
import os
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
from datetime import datetime, timezone

from iperf import IperfError, run_test

POLL_WAIT_SECONDS = 30
RETRY_SECONDS = 5


class AgentError(RuntimeError):
    """Raised when the collector is unreachable or misbehaves."""


class PairingTokenRejected(AgentError):
    """Raised when the collector rejects our pairing token: needs human
    action, so the daemon exits cleanly instead of retrying."""


def utc_now():
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def derive_hub_host(base_url):
    """The hub hostname from COLLECTOR_URL: the agent measures toward the
    same box it pairs with, so no separate host configuration is needed."""
    return urllib.parse.urlparse(base_url).hostname or ""


class CollectorClient:
    """Thin HTTP client for the collector's agent-facing API."""

    def __init__(self, base_url, pair_token, timeout=POLL_WAIT_SECONDS + 30):
        self.base_url = base_url.rstrip("/")
        self.pair_token = pair_token
        self.timeout = timeout

    def _request(self, method, path, payload=None, params=None):
        url = self.base_url + path
        if params:
            url += "?" + urllib.parse.urlencode(params)
        data = json.dumps(payload).encode("utf-8") if payload is not None else None
        request = urllib.request.Request(
            url,
            data=data,
            headers={"X-Pair-Token": self.pair_token, "Content-Type": "application/json"},
            method=method,
        )
        try:
            with urllib.request.urlopen(request, timeout=self.timeout) as response:
                return response.status, json.loads(response.read().decode("utf-8") or "{}")
        except urllib.error.HTTPError as error:
            try:
                body = json.loads(error.read().decode("utf-8"))
            except (ValueError, OSError):
                body = {}
            return error.code, body
        except (urllib.error.URLError, TimeoutError, OSError) as error:
            raise AgentError(f"collector unreachable: {error}")

    def register(self, name):
        status, body = self._request("POST", "/api/agents/register", {"name": name})
        if status == 401:
            raise PairingTokenRejected("pairing token rejected; check PAIR_TOKEN")
        return status, body

    def poll(self, agent, wait):
        return self._request(
            "GET", f"/api/agents/{agent}/commands", params={"wait": wait}
        )

    def submit(self, result):
        return self._request("POST", "/api/tests/results", result)

    def fail(self, test_id, agent):
        return self._request("POST", f"/api/tests/{test_id}/fail", {"agent": agent})


def run_one_cycle(client, agent_name, runner, poll_wait=0, log=print):
    """One register -> poll -> run -> submit pass.

    Returns the claimed command when one was delivered, else None. If the
    Test itself fails (iPerf3 error), the command is recorded as failed so
    it is not silently abandoned in history.
    """
    client.register(agent_name)
    _, body = client.poll(agent_name, poll_wait)
    command = body.get("command")
    if command is None:
        return None

    log(f"running test {command['id']}: {command['protocol']} {command['duration_seconds']}s")
    try:
        client_mbps = runner(command)
    except IperfError as error:
        log(f"test failed: {error}")
        client.fail(command["id"], agent_name)
        return None

    result = {
        "test_id": command["id"],
        "agent": agent_name,
        "server": command["server"],
        "protocol": command["protocol"],
        "duration_seconds": command["duration_seconds"],
        "client_mbps": client_mbps,
        "timestamp": utc_now(),
    }
    status, body = client.submit(result)
    if status != 200:
        log(f"submission rejected ({status}): {body}")
    return command


def daemon_loop(client, agent_name, runner, poll_wait=POLL_WAIT_SECONDS, log=print, sleep=time.sleep):
    """Run cycles forever; transient failures are logged and retried.

    Returns 0 when the pairing token is rejected: that needs human action,
    so the process exits cleanly and systemd's on-failure restart does not
    turn it into an infinite loop.
    """
    while True:
        try:
            run_one_cycle(client, agent_name, runner, poll_wait=poll_wait, log=log)
        except PairingTokenRejected as error:
            log(str(error))
            return 0
        except (AgentError, IperfError, OSError) as error:
            log(f"agent error: {error}")
            sleep(RETRY_SECONDS)


def main():
    try:
        base_url = os.environ["COLLECTOR_URL"]
        agent_name = os.environ["AGENT_NAME"].strip()
        pair_token = os.environ["PAIR_TOKEN"]
    except KeyError as error:
        print(f"missing environment variable: {error}", file=sys.stderr)
        return 2

    client = CollectorClient(base_url, pair_token)
    runner = lambda command: run_test(command, derive_hub_host(base_url))
    return daemon_loop(client, agent_name, runner)


if __name__ == "__main__":
    sys.exit(main())