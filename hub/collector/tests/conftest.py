import json
import os
import sys

sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..")))

import pytest

from app import create_app

PAIR_TOKEN = "test-pair-token"


def register(client, token=None, name="living-room"):
    """Register a client agent; returns the HTTP response."""
    headers = {"X-Pair-Token": token} if token else {}
    return client.post(
        "/api/agents/register", json={"name": name}, headers=headers
    )


@pytest.fixture()
def pair_token():
    return PAIR_TOKEN


@pytest.fixture()
def collector(tmp_path):
    """The collector booted against a temporary SQLite database."""
    app = create_app(
        database=tmp_path / "tests.db",
        pair_token=PAIR_TOKEN,
        frontend_dir=os.path.abspath(
            os.path.join(os.path.dirname(__file__), "..", "..", "..", "frontend")
        ),
    )
    app.config["TESTING"] = True
    return app


@pytest.fixture()
def client(collector):
    return collector.test_client()


@pytest.fixture()
def fixture_log():
    """An iPerf3 server-side JSON result, as it appears in an iPerf3 server log."""
    path = os.path.join(os.path.dirname(__file__), "fixtures", "iperf_result.json")
    with open(path, encoding="utf-8") as f:
        return json.load(f)