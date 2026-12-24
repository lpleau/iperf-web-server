"""Runs real iPerf3 Tests and extracts the client-side throughput number."""

import json
import subprocess


class IperfError(RuntimeError):
    """Raised when iPerf3 cannot produce a usable result."""


def build_iperf3_args(command, host):
    """Command dict (from the collector) -> iPerf3 argv, JSON output on."""
    args = [
        "iperf3",
        "-c",
        host,
        "-p",
        str(int(command["port"])),
        "-t",
        str(command["duration_seconds"]),
    ]
    if str(command.get("protocol", "")).lower() == "udp":
        args.append("-u")
    args.append("-J")
    return args


def parse_client_mbps(result):
    """Client-side throughput in Mbps from an iPerf3 -J result object.

    sum_received is the client's measured receive rate and wins; sum is the
    fallback for results that lack it. Returns None when neither is present.
    """
    end = result.get("end") or {}
    for key in ("sum_received", "sum"):
        section = end.get(key) or {}
        bits_per_second = section.get("bits_per_second")
        if bits_per_second is not None:
            return float(bits_per_second) / 1e6
    return None


def run_test(command, host):
    """Run one iPerf3 Test and return its client-side throughput in Mbps."""
    args = build_iperf3_args(command, host)
    timeout = float(command["duration_seconds"]) + 30
    try:
        proc = subprocess.run(
            args, capture_output=True, text=True, timeout=timeout
        )
    except FileNotFoundError:
        raise IperfError("iperf3 is not installed on this device")
    except subprocess.TimeoutExpired:
        raise IperfError("iperf3 timed out")
    if proc.returncode != 0:
        raise IperfError(f"iperf3 failed: {proc.stderr.strip()[:200]}")
    try:
        result = json.loads(proc.stdout)
    except ValueError:
        raise IperfError("iperf3 produced no JSON output")
    mbps = parse_client_mbps(result)
    if mbps is None:
        raise IperfError("iperf3 result contains no throughput")
    return mbps