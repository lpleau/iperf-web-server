from helpers import TRIGGER, poll_commands, register


def _fail(client, pair_token, test_id, agent="living-room"):
    return client.post(
        f"/api/tests/{test_id}/fail",
        json={"agent": agent},
        headers={"X-Pair-Token": pair_token},
    )


def test_a_failed_test_is_marked_failed_in_history(client, pair_token):
    register(client, token=pair_token)
    client.post("/api/tests/trigger", json=TRIGGER)
    command = poll_commands(client, pair_token).get_json()["command"]

    response = _fail(client, pair_token, command["id"])
    assert response.status_code == 200
    assert response.get_json()["test"]["status"] == "failed"

    tests = client.get("/api/tests").get_json()["tests"]
    assert len(tests) == 1
    assert tests[0]["status"] == "failed"
    assert tests[0]["agent"] == "living-room"


def test_failing_requires_a_pairing_token(client, pair_token):
    register(client, token=pair_token)
    client.post("/api/tests/trigger", json=TRIGGER)
    command = poll_commands(client, pair_token).get_json()["command"]
    assert client.post(f"/api/tests/{command['id']}/fail").status_code == 401


def test_one_agent_cannot_fail_another_agents_command(client, pair_token):
    register(client, token=pair_token, name="living-room")
    register(client, token=pair_token, name="garage")
    client.post("/api/tests/trigger", json=TRIGGER)
    command = poll_commands(client, pair_token).get_json()["command"]
    assert _fail(client, pair_token, command["id"], agent="garage").status_code == 404


def test_a_completed_test_cannot_be_failed(client, pair_token):
    register(client, token=pair_token)
    # A directly submitted result completes immediately; there is nothing
    # left to fail.
    client.post(
        "/api/tests/results",
        json={
            "agent": "living-room",
            "server": "iperf3-server-1",
            "protocol": "tcp",
            "duration_seconds": 10,
            "client_mbps": 943.2,
        },
        headers={"X-Pair-Token": pair_token},
    )
    tests = client.get("/api/tests").get_json()["tests"]
    assert _fail(client, pair_token, tests[0]["id"]).status_code == 404


def test_failing_an_unknown_test_is_a_404(client, pair_token):
    register(client, token=pair_token)
    assert _fail(client, pair_token, 9999).status_code == 404