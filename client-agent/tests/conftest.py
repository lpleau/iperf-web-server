import os
import sys
import threading

sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..")))
sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "..", "hub", "collector")))

import pytest
from werkzeug.serving import make_server

from app import create_app

PAIR_TOKEN = "test-pair-token"


@pytest.fixture()
def live_collector(tmp_path):
    """The collector booted against a temporary SQLite database and served
    over real HTTP, so the agent's own urllib layer is exercised end to end."""
    app = create_app(
        database=tmp_path / "agent.db",
        pair_token=PAIR_TOKEN,
        server_ports={"iperf3-server-1": 5201},
    )
    server = make_server("127.0.0.1", 0, app, threaded=True)
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    yield f"http://127.0.0.1:{server.server_port}"
    server.shutdown()
    server.server_close()