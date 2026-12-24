def test_dashboard_serves_the_trigger_controls(client):
    # The PWA is an HTTP consumer of the collector: the served page must
    # expose the trigger controls (agent, server, protocol, duration).
    response = client.get("/")
    assert response.status_code == 200
    body = response.get_data(as_text=True)
    for control in ("trigger-form", "trigger-agent", "trigger-server",
                    "trigger-protocol", "trigger-duration"):
        assert control in body


def test_dashboard_serves_the_app_script(client):
    response = client.get("/app.js")
    assert response.status_code == 200
    body = response.get_data(as_text=True)
    # Contract-level assertions only: which endpoints the app talks to.
    # Internal JS names (function identifiers) are not a contract.
    assert "/api/tests/trigger" in body
    assert "/api/servers" in body
    assert "/api/comparisons/server-client" in body
    assert "/api/comparisons/agents" in body
    assert "/api/comparisons/timeline" in body


def test_dashboard_serves_the_compare_view(client):
    # The served page must expose the compare pane and its three view tabs.
    response = client.get("/")
    assert response.status_code == 200
    body = response.get_data(as_text=True)
    assert "compare-pane" in body
    for view in ("server-client", "agents", "timeline"):
        assert f'data-view="{view}"' in body