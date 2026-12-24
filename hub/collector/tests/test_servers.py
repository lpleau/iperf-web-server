def test_servers_lists_the_configured_triggerable_servers(client):
    # The dashboard populates its server picker from this endpoint; it is
    # dashboard-facing and open on the trusted LAN like the other reads.
    response = client.get("/api/servers")
    assert response.status_code == 200
    assert response.get_json() == {
        "servers": ["iperf3-server-1", "iperf3-server-2"]
    }


def test_servers_are_listed_in_a_stable_order(client):
    # The collector fixture configures servers in insertion order; the
    # endpoint sorts so the picker is stable across polls.
    response = client.get("/api/servers")
    servers = response.get_json()["servers"]
    assert servers == sorted(servers)


def test_servers_does_not_require_a_pairing_token(client):
    # No auth: reads are open on the trusted LAN (spec security decision).
    assert client.get("/api/servers").status_code == 200