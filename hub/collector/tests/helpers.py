"""Shared helpers for the collector's seam tests."""

TRIGGER = {
    "agent": "living-room",
    "server": "iperf3-server-1",
    "protocol": "tcp",
    "duration_seconds": 10,
}


def register(client, token=None, name="living-room"):
    """Register a client agent; returns the HTTP response."""
    headers = {"X-Pair-Token": token} if token else {}
    return client.post(
        "/api/agents/register", json={"name": name}, headers=headers
    )


def poll_commands(client, pair_token, agent="living-room", wait=0):
    """Long-poll an agent's commands; returns the HTTP response."""
    return client.get(
        f"/api/agents/{agent}/commands",
        query_string={"wait": wait},
        headers={"X-Pair-Token": pair_token},
    )


def submit(client, pair_token, payload):
    """Submit a completed client-agent Test; returns the HTTP response."""
    return client.post(
        "/api/tests/results", json=payload, headers={"X-Pair-Token": pair_token}
    )


def trigger_and_fail(client, pair_token):
    """Queue a Test for the default agent, claim it, then report it failed."""
    client.post("/api/tests/trigger", json=TRIGGER)
    command = poll_commands(client, pair_token).get_json()["command"]
    return client.post(
        f"/api/tests/{command['id']}/fail",
        json={"agent": "living-room"},
        headers={"X-Pair-Token": pair_token},
    )