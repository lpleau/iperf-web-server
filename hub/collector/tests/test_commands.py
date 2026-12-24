from helpers import register

TRIGGER = {
    "agent": "living-room",
    "server": "iperf3-server-1",
    "protocol": "tcp",
    "duration_seconds": 10,
}


def _poll(client, pair_token, agent="living-room", wait=0):
    return client.get(
        f"/api/agents/{agent}/commands",
        query_string={"wait": wait},
        headers={"X-Pair-Token": pair_token},
    )


def test_long_poll_times_out_without_a_command(client, pair_token):
    register(client, token=pair_token)
    response = _poll(client, pair_token, wait=1)
    assert response.status_code == 200
    assert response.get_json()["command"] is None


def test_long_poll_requires_a_pairing_token(client):
    assert client.get("/api/agents/living-room/commands").status_code == 401


def test_long_poll_rejects_an_unregistered_agent(client, pair_token):
    response = _poll(client, pair_token, agent="nobody")
    assert response.status_code == 404


def test_claiming_a_command_marks_the_test_in_progress(client, pair_token):
    register(client, token=pair_token)
    client.post("/api/tests/trigger", json=TRIGGER)

    poll = _poll(client, pair_token)
    assert poll.get_json()["command"] is not None

    tests = client.get("/api/tests").get_json()["tests"]
    running = [test for test in tests if test["status"] == "in_progress"]
    assert len(running) == 1

    # A second poll finds nothing new: the command was claimed once.
    assert _poll(client, pair_token).get_json()["command"] is None


def test_a_command_is_only_delivered_to_its_own_agent(client, pair_token):
    register(client, token=pair_token, name="living-room")
    register(client, token=pair_token, name="garage")
    client.post("/api/tests/trigger", json=TRIGGER)

    assert _poll(client, pair_token, agent="garage").get_json()["command"] is None
    assert _poll(client, pair_token, agent="living-room").get_json()["command"] is not None