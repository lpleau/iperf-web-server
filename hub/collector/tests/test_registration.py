from conftest import register


def test_agent_registration_is_accepted_with_valid_pairing_token(client, pair_token):
    response = register(client, token=pair_token)
    assert response.status_code == 201
    agents = client.get("/api/agents").get_json()["agents"]
    assert any(agent["name"] == "living-room" for agent in agents)


def test_agent_registration_is_rejected_without_pairing_token(client):
    assert register(client).status_code == 401


def test_agent_registration_is_rejected_with_invalid_pairing_token(client):
    assert register(client, token="wrong-token").status_code == 401


def test_agent_registration_is_idempotent(client, pair_token):
    assert register(client, token=pair_token).status_code == 201
    assert register(client, token=pair_token).status_code == 200
    agents = client.get("/api/agents").get_json()["agents"]
    assert len([agent for agent in agents if agent["name"] == "living-room"]) == 1