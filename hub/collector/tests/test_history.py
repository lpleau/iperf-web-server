def test_history_is_readable_by_the_dashboard_without_a_token(client):
    response = client.get("/api/tests")
    assert response.status_code == 200
    assert response.get_json()["tests"] == []


def test_registered_agents_are_visible_to_the_dashboard(client, pair_token):
    client.post(
        "/api/agents/register",
        json={"name": "living-room"},
        headers={"X-Pair-Token": pair_token},
    )
    response = client.get("/api/agents")
    assert response.status_code == 200
    assert [agent["name"] for agent in response.get_json()["agents"]] == ["living-room"]