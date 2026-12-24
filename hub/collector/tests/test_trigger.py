from helpers import register

TRIGGER = {
    "agent": "living-room",
    "server": "iperf3-server-1",
    "protocol": "tcp",
    "duration_seconds": 10,
}


def _trigger(client, payload=None):
    return client.post("/api/tests/trigger", json=TRIGGER if payload is None else payload)


def _poll(client, pair_token, agent="living-room", wait=0):
    return client.get(
        f"/api/agents/{agent}/commands",
        query_string={"wait": wait},
        headers={"X-Pair-Token": pair_token},
    )


def test_trigger_creates_a_pending_command_for_the_agent(client, pair_token):
    register(client, token=pair_token)
    response = _trigger(client)
    assert response.status_code == 201
    assert response.get_json()["test"]["status"] == "pending"

    poll = _poll(client, pair_token)
    command = poll.get_json()["command"]
    assert command is not None
    assert command["server"] == "iperf3-server-1"
    assert command["port"] == 5201
    assert command["protocol"] == "tcp"
    assert command["duration_seconds"] == 10


def test_trigger_needs_no_token_on_the_trusted_lan(client, pair_token):
    # Dashboard-facing endpoints stay open; only agent endpoints are token-checked.
    register(client, token=pair_token)
    assert client.post("/api/tests/trigger", json=TRIGGER).status_code == 201


def test_trigger_rejects_an_unregistered_agent(client):
    assert _trigger(client).status_code == 404


def test_trigger_rejects_an_unknown_server(client, pair_token):
    register(client, token=pair_token)
    response = _trigger(client, dict(TRIGGER, server="iperf3-server-9"))
    assert response.status_code == 400


def test_trigger_rejects_a_bad_protocol(client, pair_token):
    register(client, token=pair_token)
    assert _trigger(client, dict(TRIGGER, protocol="sctp")).status_code == 400


def test_trigger_rejects_a_bad_duration(client, pair_token):
    register(client, token=pair_token)
    assert _trigger(client, dict(TRIGGER, duration_seconds=0)).status_code == 400