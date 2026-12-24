def test_collector_serves_the_dashboard(client):
    response = client.get("/")
    assert response.status_code == 200
    assert b"Test history" in response.data
    assert b"manifest" in response.data


def test_dashboard_is_installable_as_a_pwa(client):
    assert client.get("/manifest.webmanifest").status_code == 200
    assert client.get("/sw.js").status_code == 200
    assert client.get("/icons/icon-192.png").status_code == 200
    assert client.get("/icons/icon-512.png").status_code == 200