"""Shared helpers for the collector's seam tests."""


def register(client, token=None, name="living-room"):
    """Register a client agent; returns the HTTP response."""
    headers = {"X-Pair-Token": token} if token else {}
    return client.post(
        "/api/agents/register", json={"name": name}, headers=headers
    )