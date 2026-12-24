import pytest

import ingestion
from helpers import TRIGGER, poll_commands, register


def _submit(client, pair_token, **overrides):
    """Submit a completed client-side Test over HTTP."""
    payload = {
        "agent": "living-room",
        "server": "iperf3-server-1",
        "protocol": "tcp",
        "duration_seconds": 10,
        "timestamp": "2026-12-23T19:40:10Z",
    }
    payload.update(overrides)
    return client.post(
        "/api/tests/results", json=payload, headers={"X-Pair-Token": pair_token}
    )


def _trigger_and_fail(client, pair_token):
    """Queue a Test, claim it, and report it failed."""
    client.post("/api/tests/trigger", json=TRIGGER)
    command = poll_commands(client, pair_token).get_json()["command"]
    client.post(
        f"/api/tests/{command['id']}/fail",
        json={"agent": "living-room"},
        headers={"X-Pair-Token": pair_token},
    )


def test_server_client_comparison_pairs_both_ends_of_each_test(
    client, pair_token, collector, fixture_log
):
    register(client, token=pair_token)
    # Two completed Tests on the same server/protocol/duration. The second
    # sits outside the ingestion correlation window, so only the first gets
    # a server-side number — the pairing is per Test, not per server.
    _submit(client, pair_token, client_mbps=943.2, timestamp="2026-12-23T19:40:10Z")
    _submit(client, pair_token, client_mbps=871.5, timestamp="2026-12-23T19:45:00Z")
    ingestion.ingest_iperf_json(
        "iperf3-server-1", fixture_log, collector.config["DATABASE"]
    )
    # A pending and a failed Test carry no numbers and must not appear.
    client.post("/api/tests/trigger", json=TRIGGER)
    _trigger_and_fail(client, pair_token)

    response = client.get("/api/comparisons/server-client")
    assert response.status_code == 200
    comparisons = response.get_json()["comparisons"]
    assert len(comparisons) == 2
    # Newest first, the same order as history.
    assert comparisons[0]["client_mbps"] == 871.5
    assert comparisons[0]["server_mbps"] is None
    assert comparisons[1]["client_mbps"] == 943.2
    assert comparisons[1]["server_mbps"] == 943.0
    assert comparisons[1]["agent"] == "living-room"
    assert comparisons[1]["server"] == "iperf3-server-1"
    assert comparisons[1]["protocol"] == "tcp"
    assert comparisons[1]["duration_seconds"] == 10


def test_agents_are_compared_side_by_side(client, pair_token, collector, fixture_log):
    register(client, token=pair_token)
    register(client, token=pair_token, name="kitchen")
    _submit(client, pair_token, client_mbps=943.2, timestamp="2026-12-23T19:40:10Z")
    _submit(client, pair_token, client_mbps=871.5, timestamp="2026-12-23T19:41:00Z")
    # A server-side-only result (no client agent) must not be attributed to
    # any agent's comparison.
    ingestion.ingest_iperf_json(
        "iperf3-server-2", fixture_log, collector.config["DATABASE"]
    )

    response = client.get("/api/comparisons/agents")
    assert response.status_code == 200
    comparisons = response.get_json()["comparisons"]
    # Every registered agent appears, even with no completed Tests.
    assert [entry["agent"] for entry in comparisons] == ["kitchen", "living-room"]
    kitchen, living = comparisons
    assert kitchen == {
        "agent": "kitchen",
        "completed_tests": 0,
        "latest_client_mbps": None,
        "best_client_mbps": None,
        "average_client_mbps": None,
    }
    assert living["completed_tests"] == 2
    # Latest is the most recent completed Test, not the best one.
    assert living["latest_client_mbps"] == 871.5
    assert living["best_client_mbps"] == 943.2
    assert living["average_client_mbps"] == pytest.approx(907.35)


def test_timeline_shows_one_device_tests_over_time(client, pair_token):
    register(client, token=pair_token)
    register(client, token=pair_token, name="kitchen")
    _submit(client, pair_token, client_mbps=943.2, timestamp="2026-12-23T19:40:10Z")
    _submit(
        client,
        pair_token,
        client_mbps=500.0,
        server="iperf3-server-2",
        timestamp="2026-12-23T19:41:00Z",
    )
    _submit(
        client,
        pair_token,
        agent="kitchen",
        client_mbps=300.0,
        timestamp="2026-12-23T19:42:00Z",
    )
    _trigger_and_fail(client, pair_token)

    response = client.get(
        "/api/comparisons/timeline", query_string={"agent": "living-room"}
    )
    assert response.status_code == 200
    comparisons = response.get_json()["comparisons"]
    assert len(comparisons) == 3
    assert [entry["status"] for entry in comparisons] == [
        "completed",
        "completed",
        "failed",
    ]
    # A timeline reads forward in time: oldest first.
    ids = [entry["id"] for entry in comparisons]
    assert ids == sorted(ids)
    assert all(entry["agent"] == "living-room" for entry in comparisons)


def test_timeline_can_filter_by_server(client, pair_token):
    register(client, token=pair_token)
    register(client, token=pair_token, name="kitchen")
    _submit(client, pair_token, client_mbps=943.2, timestamp="2026-12-23T19:40:10Z")
    _submit(
        client,
        pair_token,
        agent="kitchen",
        client_mbps=300.0,
        timestamp="2026-12-23T19:41:00Z",
    )
    # A pending Test on server-1: the timeline shows live state too.
    client.post("/api/tests/trigger", json=TRIGGER)

    response = client.get(
        "/api/comparisons/timeline", query_string={"server": "iperf3-server-1"}
    )
    assert response.status_code == 200
    comparisons = response.get_json()["comparisons"]
    assert [entry["status"] for entry in comparisons] == [
        "completed",
        "completed",
        "pending",
    ]
    assert all(entry["server"] == "iperf3-server-1" for entry in comparisons)
    assert comparisons[-1]["client_mbps"] is None


def test_timeline_shows_a_claimed_test_as_in_progress(client, pair_token):
    register(client, token=pair_token)
    client.post("/api/tests/trigger", json=TRIGGER)
    poll_commands(client, pair_token)

    response = client.get(
        "/api/comparisons/timeline", query_string={"agent": "living-room"}
    )
    assert response.status_code == 200
    comparisons = response.get_json()["comparisons"]
    assert len(comparisons) == 1
    assert comparisons[0]["status"] == "in_progress"
    assert comparisons[0]["client_mbps"] is None


def test_timeline_requires_exactly_one_of_agent_or_server(client):
    assert client.get("/api/comparisons/timeline").status_code == 400
    assert (
        client.get(
            "/api/comparisons/timeline",
            query_string={"agent": "living-room", "server": "iperf3-server-1"},
        ).status_code
        == 400
    )


def test_comparison_reads_are_open_on_the_trusted_lan(client):
    # Dashboard-facing reads: no pairing token, per the spec security decision.
    assert client.get("/api/comparisons/server-client").status_code == 200
    assert client.get("/api/comparisons/agents").status_code == 200
    assert (
        client.get("/api/comparisons/timeline", query_string={"agent": "ghost"}).status_code
        == 200
    )