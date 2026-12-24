from helpers import register


def test_up_to_four_agents_can_register(client, pair_token):
    for index in range(1, 5):
        response = register(client, token=pair_token, name=f"agent-{index}")
        assert response.status_code == 201


def test_a_fifth_agent_is_rejected(client, pair_token):
    for index in range(1, 5):
        register(client, token=pair_token, name=f"agent-{index}")
    rejected = register(client, token=pair_token, name="agent-5")
    assert rejected.status_code == 409

    # Re-registering a known agent stays accepted even at the cap.
    assert register(client, token=pair_token, name="agent-1").status_code == 200