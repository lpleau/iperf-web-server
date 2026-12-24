"""Stack-shape checks for hub provisioning (ticket #7).

These guard the provisioning acceptance criteria against regressions: the
compose stack brings up the collector plus a configurable 1-2 iPerf3 servers,
the legacy single-host dashboard and Docker-stats proxy stay retired, the
pairing token is wired from the environment, and the provision script
announces the hub as iperfserver.local. The collector's behavior itself is
covered at the HTTP seam in hub/collector/tests.
"""

from pathlib import Path

import yaml

REPO_ROOT = Path(__file__).resolve().parents[2]
HUB = REPO_ROOT / "hub"


def load_compose():
    with open(HUB / "docker-compose.yaml", encoding="utf-8") as handle:
        return yaml.safe_load(handle)


def test_compose_brings_up_collector_and_configurable_servers():
    services = load_compose()["services"]
    assert "collector" in services
    assert "iperf3-server-1" in services

    # The collector builds the platform image from the repo root and serves
    # the frontend on 8090.
    build = services["collector"]["build"]
    assert build["context"] == ".."
    assert build["dockerfile"] == "hub/collector/Dockerfile"
    assert "8090:8090" in services["collector"]["ports"]

    # Server count is configurable, 1-2: server-1 always runs, server-2
    # joins via the second-server profile.
    assert "profiles" not in services["iperf3-server-1"]
    assert services["iperf3-server-2"]["profiles"] == ["second-server"]


def test_compose_retires_the_legacy_dashboard():
    services = load_compose()["services"]
    assert "iperf-dashboard" not in services
    assert "logs-web" not in services
    assert not (HUB / "legacy-dashboard").exists()


def test_collector_pairing_token_comes_from_the_environment():
    environment = load_compose()["services"]["collector"]["environment"]
    assert environment["PAIR_TOKEN"].startswith("${PAIR_TOKEN")
    assert environment["RUN_LOG_WATCHER"] == "1"


def test_env_example_documents_the_stack_configuration():
    example = (HUB / ".env.example").read_text(encoding="utf-8")
    assert "PAIR_TOKEN=" in example
    assert "IPERF_CONTAINERS=" in example
    assert "SERVER_PORTS=" in example
    assert "second-server" in example


def test_provision_script_announces_the_hub_on_the_lan():
    script = HUB / "provision.sh"
    assert script.exists()
    text = script.read_text(encoding="utf-8")
    # The executable bit travels in git (update-index --chmod=+x); on a
    # fresh checkout the shebang plus git mode is what makes ./provision.sh
    # runnable.
    assert text.startswith("#!/usr/bin/env sh")
    for marker in ("avahi-daemon", "iperfserver", "hostnamectl", "docker compose"):
        assert marker in text