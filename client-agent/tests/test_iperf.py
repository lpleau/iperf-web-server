import json
import os

import iperf
import pytest

FIXTURE = os.path.join(os.path.dirname(__file__), "fixtures", "iperf_client_result.json")

COMMAND = {
    "id": 7,
    "agent": "living-room",
    "server": "iperf3-server-1",
    "port": 5201,
    "protocol": "tcp",
    "duration_seconds": 10,
}


@pytest.fixture()
def client_result():
    with open(FIXTURE, encoding="utf-8") as f:
        return json.load(f)


def test_parse_client_mbps_reads_sum_received(client_result):
    # Client-side throughput is what sum_received reports; sum_sent on the
    # same run is lower and must not be used.
    assert iperf.parse_client_mbps(client_result) == 943.0


def test_parse_client_mbps_falls_back_to_sum(client_result):
    without_received = {"end": {"sum": client_result["end"]["sum"]}}
    assert iperf.parse_client_mbps(without_received) == 943.0


def test_parse_client_mbps_returns_none_without_an_end_section():
    assert iperf.parse_client_mbps({"start": {}}) is None


def test_build_args_for_a_tcp_command():
    assert iperf.build_iperf3_args(COMMAND, "10.0.0.5") == [
        "iperf3",
        "-c",
        "10.0.0.5",
        "-p",
        "5201",
        "-t",
        "10",
        "-J",
    ]


def test_build_args_for_a_udp_command():
    udp = dict(COMMAND, protocol="udp")
    assert "-u" in iperf.build_iperf3_args(udp, "10.0.0.5")


def test_build_args_uses_the_commands_port_and_duration():
    command = dict(COMMAND, port=5202, duration_seconds=30)
    args = iperf.build_iperf3_args(command, "10.0.0.5")
    assert args[args.index("-p") + 1] == "5202"
    assert args[args.index("-t") + 1] == "30"