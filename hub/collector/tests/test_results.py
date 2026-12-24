RESULT = {
    "agent": "living-room",
    "server": "iperf3-server-1",
    "protocol": "tcp",
    "duration_seconds": 10,
    "client_mbps": 943.2,
    "timestamp": "2026-12-23T19:45:00Z",
}


from conftest import register


def _submit(client, pair_token, payload):
    return client.post(
        "/api/tests/results", json=payload, headers={"X-Pair-Token": pair_token}
    )


def test_submitted_client_agent_result_appears_in_history(client, pair_token):
    register(client, token=pair_token)
    response = _submit(client, pair_token, RESULT)
    assert response.status_code == 201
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


def test_result_submission_is_rejected_without_pairing_token(client):
    response = client.post("/api/tests/results", json=RESULT)
    assert response.status_code == 401


def test_result_submission_is_rejected_for_unregistered_agent(client, pair_token):
    response = _submit(client, pair_token, RESULT)
    assert response.status_code == 404


def test_result_submission_rejects_malformed_payload(client, pair_token):
    register(client, token=pair_token)
    response = _submit(client, pair_token, {"agent": "living-room"})
    assert response.status_code == 400


def test_result_submission_rejects_unknown_protocol(client, pair_token):
    register(client, token=pair_token)
    response = _submit(client, pair_token, dict(RESULT, protocol="sctp"))
    assert response.status_code == 400


def test_result_submission_rejects_malformed_timestamp(client, pair_token):
    register(client, token=pair_token)
    response = _submit(client, pair_token, dict(RESULT, timestamp="not-a-timestamp"))
    assert response.status_code == 400