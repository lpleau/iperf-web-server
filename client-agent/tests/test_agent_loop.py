import json
import urllib.request

import pytest

from agent import AgentError, CollectorClient, daemon_loop, derive_hub_host, run_one_cycle
from iperf import IperfError

TRIGGER = {
    "agent": "kitchen",
    "server": "iperf3-server-1",
    "protocol": "tcp",
    "duration_seconds": 10,
}


def _trigger(base_url, payload=TRIGGER):
    request = urllib.request.Request(
        base_url + "/api/tests/trigger",
        data=json.dumps(payload).encode("utf-8"),
        headers={"Content-Type": "application/json"},
        method="POST",
    )
    with urllib.request.urlopen(request) as response:
        return json.load(response)


def _list_tests(base_url):
    with urllib.request.urlopen(base_url + "/api/tests") as response:
        return json.load(response)["tests"]


def test_agent_registers_and_completes_its_triggered_test(live_collector):
    # Real flow: the agent registers itself, then the dashboard triggers it.
    client = CollectorClient(live_collector, "test-pair-token")
    client.register("kitchen")
    _trigger(live_collector)
    calls = []

    def runner(command):
        calls.append(command)
        return 943.2

    run_one_cycle(client, "kitchen", runner)

    assert len(calls) == 1
    assert calls[0]["server"] == "iperf3-server-1"
    assert calls[0]["port"] == 5201
    assert calls[0]["duration_seconds"] == 10

    tests = _list_tests(live_collector)
    assert len(tests) == 1
    entry = tests[0]
    assert entry["status"] == "completed"
    assert entry["agent"] == "kitchen"
    assert entry["client_mbps"] == 943.2


def test_run_one_cycle_is_a_no_op_without_a_command(live_collector):
    client = CollectorClient(live_collector, "test-pair-token")
    calls = []
    run_one_cycle(client, "kitchen", lambda command: calls.append(command))
    assert calls == []
    assert _list_tests(live_collector) == []


def test_run_one_cycle_is_rejected_with_a_bad_pairing_token(live_collector):
    client = CollectorClient(live_collector, "wrong-token")
    with pytest.raises(AgentError):
        run_one_cycle(client, "kitchen", lambda command: None)


def test_derive_hub_host_from_the_collector_url():
    # The agent measures toward the same box it pairs with, so the hub host
    # comes from COLLECTOR_URL and needs no separate configuration.
    assert derive_hub_host("http://iperfserver.local:8090") == "iperfserver.local"
    assert derive_hub_host("http://10.0.0.5:8090/") == "10.0.0.5"


def test_a_failed_runner_marks_the_test_failed_not_abandoned(live_collector):
    client = CollectorClient(live_collector, "test-pair-token")
    client.register("kitchen")
    _trigger(live_collector)

    def runner(command):
        raise IperfError("iperf3 failed: connection refused")

    run_one_cycle(client, "kitchen", runner)

    tests = _list_tests(live_collector)
    assert len(tests) == 1
    assert tests[0]["status"] == "failed"


def test_daemon_loop_gives_up_on_a_rejected_pairing_token(live_collector):
    client = CollectorClient(live_collector, "wrong-token")
    # A rejected token needs human action: exit cleanly (0) so systemd's
    # on-failure restart does not spin, with the reason left in journald.
    assert daemon_loop(client, "kitchen", lambda command: None) == 0