def _register(client, token=None, name="living-room"):
    headers = {"X-Pair-Token": token} if token else {}
    return client.post("/api/agents/register", json={"name": name}, headers=headers)


def test_agent_registration_is_accepted_with_valid_pairing_token(client, pair_token):
    response = _register(client, token=pair_token)
    assert response.status_code == 201
    agents = client.get("/api/agents").get_json()["agents"]
    assert any(agent["name"] == "living-room" for agent in agents)


def test_agent_registration_is_rejected_without_pairing_token(client):
    assert _register(client).status_code == 401


def test_agent_registration_is_rejected_with_invalid_pairing_token(client):
    assert _register(client, token="wrong-token").status_code == 401