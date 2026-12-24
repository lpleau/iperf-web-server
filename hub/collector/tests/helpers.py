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