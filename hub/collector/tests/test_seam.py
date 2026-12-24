def test_seam_simulated_client_agent_and_dashboard_drive_the_collector_end_to_end(
    client, pair_token
):
    # Simulated client agent: register, then submit a completed Test.
    register = client.post(
        "/api/agents/register",
        json={"name": "living-room"},
        headers={"X-Pair-Token": pair_token},
    )
    assert register.status_code == 201

    submit = client.post(
        "/api/tests/results",
        json={
            "agent": "living-room",
            "server": "iperf3-server-1",
            "protocol": "tcp",
            "duration_seconds": 10,
            "client_mbps": 943.2,
            "timestamp": "2026-12-23T19:45:00Z",
        },
        headers={"X-Pair-Token": pair_token},
    )
    assert submit.status_code == 201

    # Simulated dashboard: read history and agents without a token.
    tests = client.get("/api/tests").get_json()["tests"]
    assert len(tests) == 1
    entry = tests[0]
    assert entry["agent"] == "living-room"
    assert entry["server"] == "iperf3-server-1"
    assert entry["protocol"] == "tcp"
    assert entry["duration_seconds"] == 10
    assert entry["timestamp"] == "2026-12-23T19:45:00Z"
    assert entry["client_mbps"] == 943.2
    assert entry["status"] == "completed"

    agents = client.get("/api/agents").get_json()["agents"]
    assert [agent["name"] for agent in agents] == ["living-room"]