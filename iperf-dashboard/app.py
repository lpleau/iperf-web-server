import os
import time
import json
import threading
from json import JSONDecodeError
from flask import Flask, Response, render_template_string
import docker

app = Flask(__name__)

containers = [
    name.strip()
    for name in os.environ.get(
        "IPERF_CONTAINERS",
        "iperf3-server-1,iperf3-server-2,iperf3-server-3,iperf3-server-4"
    ).split(",")
]

DATA_FILE = os.environ.get("DATA_FILE", "/data/last_iperf_results.json")

lock = threading.Lock()
previous_stats = {}

latest = {
    name: {
        "rx_mbps": 0,
        "tx_mbps": 0,
        "active_mbps": 0,
        "updated": None,
        "status": "waiting",
        "last_iperf": None
    }
    for name in containers
}


def format_time(ts=None):
    if ts is None:
        ts = time.time()
    return time.strftime("%Y-%m-%d %H:%M:%S", time.localtime(ts))


def bps_to_mbps(value):
    if value is None:
        return None
    return round(float(value) / 1_000_000, 2)


def load_saved_results():
    try:
        if os.path.exists(DATA_FILE):
            with open(DATA_FILE, "r") as f:
                data = json.load(f)

            with lock:
                for name in containers:
                    if name in data:
                        latest[name]["last_iperf"] = data[name]
    except Exception as e:
        print(f"Could not load saved iperf results: {e}")


def save_results():
    try:
        os.makedirs(os.path.dirname(DATA_FILE), exist_ok=True)

        data = {}
        with lock:
            for name in containers:
                data[name] = latest[name].get("last_iperf")

        tmp = DATA_FILE + ".tmp"
        with open(tmp, "w") as f:
            json.dump(data, f, indent=2)

        os.replace(tmp, DATA_FILE)

    except Exception as e:
        print(f"Could not save iperf results: {e}")


def get_network_bytes(stats):
    networks = stats.get("networks", {})
    rx_bytes = 0
    tx_bytes = 0

    for interface in networks.values():
        rx_bytes += interface.get("rx_bytes", 0)
        tx_bytes += interface.get("tx_bytes", 0)

    return rx_bytes, tx_bytes


def monitor_live_docker_stats():
    client = docker.from_env()

    while True:
        for container_name in containers:
            now = time.time()

            try:
                container = client.containers.get(container_name)
                stats = container.stats(stream=False)

                rx_bytes, tx_bytes = get_network_bytes(stats)

                if container_name in previous_stats:
                    prev_time, prev_rx, prev_tx = previous_stats[container_name]
                    elapsed = max(now - prev_time, 0.001)

                    rx_mbps = max(0, (rx_bytes - prev_rx) * 8 / elapsed / 1_000_000)
                    tx_mbps = max(0, (tx_bytes - prev_tx) * 8 / elapsed / 1_000_000)
                    active_mbps = max(rx_mbps, tx_mbps)

                    with lock:
                        latest[container_name]["rx_mbps"] = round(rx_mbps, 2)
                        latest[container_name]["tx_mbps"] = round(tx_mbps, 2)
                        latest[container_name]["active_mbps"] = round(active_mbps, 2)
                        latest[container_name]["updated"] = format_time(now)
                        latest[container_name]["status"] = "running"

                previous_stats[container_name] = (now, rx_bytes, tx_bytes)

            except Exception as e:
                with lock:
                    latest[container_name]["status"] = f"stats error: {e}"
                    latest[container_name]["updated"] = format_time()

        time.sleep(1)


def get_bps(section):
    if not isinstance(section, dict):
        return None
    return section.get("bits_per_second")


def get_seconds(section):
    if not isinstance(section, dict):
        return None
    return section.get("seconds")


def parse_iperf_json_result(container_name, obj):
    start = obj.get("start", {})
    end = obj.get("end", {})
    intervals = obj.get("intervals", [])

    test_start = start.get("test_start", {})

    protocol = test_start.get("protocol", "unknown")
    reverse = bool(test_start.get("reverse", 0))
    duration_requested = test_start.get("duration")

    timestamp = start.get("timestamp", {})
    start_time = timestamp.get("time")

    if not start_time:
        start_time = format_time()

    # TCP usually has sum_sent and sum_received.
    sum_sent = end.get("sum_sent")
    sum_received = end.get("sum_received")

    # UDP may use "sum" in some iperf3 versions.
    sum_udp = end.get("sum")

    sender_bps = get_bps(sum_sent)
    receiver_bps = get_bps(sum_received)

    if receiver_bps is None and sum_udp:
        receiver_bps = get_bps(sum_udp)

    sender_seconds = get_seconds(sum_sent)
    receiver_seconds = get_seconds(sum_received)
    udp_seconds = get_seconds(sum_udp)

    duration = (
        receiver_seconds
        or sender_seconds
        or udp_seconds
        or duration_requested
    )

    # Peak interval value from iperf intervals.
    peak_bps = None
    for interval in intervals:
        interval_sum = interval.get("sum", {})
        interval_bps = interval_sum.get("bits_per_second")
        if interval_bps is not None:
            if peak_bps is None or interval_bps > peak_bps:
                peak_bps = interval_bps

    if reverse:
        direction = "reverse / server TX"
        comparable_note = "Compare server sender Mbps with client receiver line"
        comparable_mbps = bps_to_mbps(sender_bps)
    else:
        direction = "normal / server RX"
        comparable_note = "Compare server receiver Mbps with client receiver line"
        comparable_mbps = bps_to_mbps(receiver_bps)

    result = {
        "source": "iperf3 server JSON",
        "server": container_name,
        "protocol": protocol,
        "direction": direction,
        "reverse": reverse,
        "start_time": start_time,
        "end_time": format_time(),
        "duration_seconds": round(float(duration), 2) if duration is not None else None,

        "server_sender_mbps": bps_to_mbps(sender_bps),
        "server_receiver_mbps": bps_to_mbps(receiver_bps),
        "comparable_mbps": comparable_mbps,
        "peak_interval_mbps": bps_to_mbps(peak_bps),

        "compare_note": comparable_note
    }

    with lock:
        latest[container_name]["last_iperf"] = result

    save_results()


def watch_iperf_json_logs(container_name):
    client = docker.from_env()
    decoder = json.JSONDecoder()

    while True:
        try:
            container = client.containers.get(container_name)

            buffer = ""

            # tail=1000 lets the dashboard pick up recent completed tests after restart.
            for chunk in container.logs(stream=True, follow=True, tail=1000):
                text = chunk.decode("utf-8", errors="ignore")
                buffer += text

                while True:
                    start_idx = buffer.find("{")

                    if start_idx == -1:
                        # No JSON start yet.
                        if len(buffer) > 10000:
                            buffer = ""
                        break

                    if start_idx > 0:
                        buffer = buffer[start_idx:]

                    try:
                        obj, end_idx = decoder.raw_decode(buffer)
                    except JSONDecodeError:
                        # JSON object not complete yet.
                        if len(buffer) > 5_000_000:
                            buffer = ""
                        break

                    # Successfully parsed one complete JSON object.
                    parse_iperf_json_result(container_name, obj)

                    buffer = buffer[end_idx:]

        except Exception as e:
            with lock:
                latest[container_name]["status"] = f"log error: {e}"
                latest[container_name]["updated"] = format_time()

            time.sleep(5)


@app.route("/")
def index():
    return render_template_string("""
<!doctype html>
<html>
<head>
    <title>iperf3 Dashboard</title>
    <style>
        body {
            font-family: Arial, sans-serif;
            background: #111;
            color: #eee;
            margin: 30px;
        }

        h1 {
            color: #00d084;
        }

        h2 {
            margin-top: 35px;
        }

        table {
            border-collapse: collapse;
            width: 100%;
            background: #1b1b1b;
            margin-bottom: 25px;
        }

        th, td {
            padding: 12px;
            border-bottom: 1px solid #333;
            text-align: left;
            vertical-align: top;
        }

        th {
            background: #222;
        }

        .speed {
            color: #00d084;
            font-size: 1.2em;
            font-weight: bold;
        }

        .rx {
            color: #4da3ff;
            font-weight: bold;
        }

        .tx {
            color: #ffcc00;
            font-weight: bold;
        }

        .muted {
            color: #aaa;
        }

        code {
            color: #ccc;
        }
    </style>
</head>
<body>
    <h1>iperf3 Dashboard</h1>

    <p>
        Live numbers are from Docker network counters and may not exactly match iperf.<br>
        Last completed test results are parsed from <code>iperf3 --json</code> server logs.
    </p>

    <h2>Live Docker Network Speeds</h2>

    <table>
        <thead>
            <tr>
                <th>Server</th>
                <th>Active Mbps</th>
                <th>RX Mbps</th>
                <th>TX Mbps</th>
                <th>Status</th>
                <th>Updated</th>
            </tr>
        </thead>
        <tbody id="liveRows"></tbody>
    </table>

    <h2>Last Completed iperf3 Test</h2>

    <table>
        <thead>
            <tr>
                <th>Server</th>
                <th>Direction</th>
                <th>Comparable Mbps</th>
                <th>Server Receiver Mbps</th>
                <th>Server Sender Mbps</th>
                <th>Peak Interval Mbps</th>
                <th>Duration</th>
                <th>Start</th>
                <th>End</th>
                <th>Note</th>
            </tr>
        </thead>
        <tbody id="iperfRows"></tbody>
    </table>

    <script>
        function val(x) {
            if (x === null || x === undefined) return "-";
            return x;
        }

        function mbps(x) {
            if (x === null || x === undefined) return "-";
            return `${x} Mbps`;
        }

        async function update() {
            const response = await fetch("/api/speeds");
            const data = await response.json();

            const liveRows = document.getElementById("liveRows");
            const iperfRows = document.getElementById("iperfRows");

            liveRows.innerHTML = "";
            iperfRows.innerHTML = "";

            for (const [name, info] of Object.entries(data)) {
                liveRows.innerHTML += `
                    <tr>
                        <td>${name}</td>
                        <td><span class="speed">${mbps(info.active_mbps)}</span></td>
                        <td><span class="rx">${mbps(info.rx_mbps)}</span></td>
                        <td><span class="tx">${mbps(info.tx_mbps)}</span></td>
                        <td>${val(info.status)}</td>
                        <td>${val(info.updated)}</td>
                    </tr>
                `;

                if (info.last_iperf) {
                    const r = info.last_iperf;

                    iperfRows.innerHTML += `
                        <tr>
                            <td>${name}</td>
                            <td>${val(r.direction)}</td>
                            <td><span class="speed">${mbps(r.comparable_mbps)}</span></td>
                            <td><span class="rx">${mbps(r.server_receiver_mbps)}</span></td>
                            <td><span class="tx">${mbps(r.server_sender_mbps)}</span></td>
                            <td>${mbps(r.peak_interval_mbps)}</td>
                            <td>${val(r.duration_seconds)}s</td>
                            <td>${val(r.start_time)}</td>
                            <td>${val(r.end_time)}</td>
                            <td class="muted">${val(r.compare_note)}</td>
                        </tr>
                    `;
                } else {
                    iperfRows.innerHTML += `
                        <tr>
                            <td>${name}</td>
                            <td colspan="9" class="muted">No completed iperf JSON result seen yet</td>
                        </tr>
                    `;
                }
            }
        }

        setInterval(update, 1000);
        update();
    </script>
</body>
</html>
""")


@app.route("/api/speeds")
def api_speeds():
    with lock:
        return Response(json.dumps(latest), mimetype="application/json")


if __name__ == "__main__":
    load_saved_results()

    stats_thread = threading.Thread(target=monitor_live_docker_stats, daemon=True)
    stats_thread.start()

    for container_name in containers:
        t = threading.Thread(
            target=watch_iperf_json_logs,
            args=(container_name,),
            daemon=True
        )
        t.start()

    app.run(host="0.0.0.0", port=8080)