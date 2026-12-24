from datetime import datetime, timezone

import db

# Server-side results are correlated with client-side Tests of the same server
# and protocol whose timestamps fall within this window.
CORRELATION_WINDOW_SECONDS = 180


def _bps_to_mbps(value):
    if value is None:
        return None
    return round(float(value) / 1_000_000, 2)


def parse_timestamp(value):
    """Parse an ISO-8601 timestamp into an aware datetime (naive input is
    read as UTC). Returns None for anything unparseable."""
    if not isinstance(value, str) or not value:
        return None
    try:
        parsed = datetime.fromisoformat(value.replace("Z", "+00:00"))
    except ValueError:
        return None
    if parsed.tzinfo is None:
        parsed = parsed.replace(tzinfo=timezone.utc)
    return parsed


def parse_iperf_result(obj):
    """Extract the server-side numbers from one iPerf3 JSON result."""
    start = obj.get("start", {})
    end = obj.get("end", {})
    test_start = start.get("test_start", {})

    protocol = (test_start.get("protocol") or "unknown").lower()
    reverse = bool(test_start.get("reverse", 0))

    timestamp = start.get("timestamp", {}).get("time") or db.utc_now()

    sum_sent = end.get("sum_sent")
    sum_received = end.get("sum_received")
    sum_udp = end.get("sum")

    if reverse:
        comparable = sum_sent
    else:
        comparable = sum_received if sum_received else sum_udp

    duration = None
    for section in (sum_received, sum_sent, sum_udp):
        if isinstance(section, dict) and section.get("seconds") is not None:
            duration = section["seconds"]
            break
    if duration is None:
        duration = test_start.get("duration")

    server_mbps = _bps_to_mbps(
        comparable.get("bits_per_second") if isinstance(comparable, dict) else None
    )

    return {
        "protocol": protocol,
        "duration_seconds": round(float(duration), 2) if duration is not None else None,
        "timestamp": timestamp,
        "server_mbps": server_mbps,
    }


def ingest_iperf_json(server, obj, database):
    """Record one server-side iPerf3 JSON result from an iPerf3 server log.

    Fills in the server-side throughput of a matching client-side Test when
    one exists; otherwise records a server-side-only history entry.
    """
    parsed = parse_iperf_result(obj)
    server_time = parse_timestamp(parsed["timestamp"])

    if server_time is not None:
        for candidate in db.pending_server_results(
            database, server, parsed["protocol"], parsed["duration_seconds"]
        ):
            candidate_time = parse_timestamp(candidate["timestamp"])
            if candidate_time is None:
                continue
            drift = abs((server_time - candidate_time).total_seconds())
            if drift <= CORRELATION_WINDOW_SECONDS:
                db.update_test_server_mbps(
                    database, candidate["id"], parsed["server_mbps"]
                )
                return candidate["id"]

    return db.insert_test(
        database,
        {
            "agent": None,
            "server": server,
            "protocol": parsed["protocol"],
            "duration_seconds": parsed["duration_seconds"],
            "timestamp": parsed["timestamp"],
            "client_mbps": None,
            "server_mbps": parsed["server_mbps"],
            "status": "completed",
        },
    )