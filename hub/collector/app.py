import json
import os
import secrets
import threading
import time

from flask import Flask, jsonify, request, send_from_directory

import db
from ingestion import ingest_iperf_json, parse_timestamp

DEFAULT_FRONTEND_DIR = os.path.abspath(
    os.path.join(os.path.dirname(__file__), "..", "..", "frontend")
)

REQUIRED_RESULT_FIELDS = ("agent", "server", "protocol", "duration_seconds", "client_mbps")

# The spec caps a hub at four client agents.
MAX_AGENTS = 4

# Long-poll wait ceiling, so a stuck client cannot pin a request forever.
MAX_POLL_WAIT_SECONDS = 60
POLL_INTERVAL_SECONDS = 0.5

DEFAULT_SERVER_PORTS = {"iperf3-server-1": 5201, "iperf3-server-2": 5202}


def resolve_server_ports(server_ports):
    """Server name -> iPerf3 port map: argument, else SERVER_PORTS env JSON,
    else the two-server default."""
    if server_ports:
        return {str(name): int(port) for name, port in server_ports.items()}
    raw = os.environ.get("SERVER_PORTS", "").strip()
    if raw:
        try:
            parsed = json.loads(raw)
            return {str(name): int(port) for name, port in parsed.items()}
        except (ValueError, TypeError):
            pass
    return dict(DEFAULT_SERVER_PORTS)


def create_app(database=None, pair_token=None, server_ports=None, frontend_dir=None):
    app = Flask(__name__)
    app.config["DATABASE"] = str(
        database or os.environ.get("DATA_FILE", "/data/collector.db")
    )

    token = pair_token or os.environ.get("PAIR_TOKEN")
    if not token:
        token = secrets.token_hex(16)
        app.logger.warning("PAIR_TOKEN unset; generated token: %s", token)
    app.config["PAIR_TOKEN"] = token

    app.config["FRONTEND_DIR"] = frontend_dir or os.environ.get(
        "FRONTEND_DIR", DEFAULT_FRONTEND_DIR
    )

    app.config["SERVER_PORTS"] = resolve_server_ports(server_ports)

    db.init_db(app.config["DATABASE"])

    def require_pair_token():
        """None when the request carries a valid pairing token; otherwise
        the error response to return."""
        provided = request.headers.get("X-Pair-Token", "").encode("utf-8")
        expected = app.config["PAIR_TOKEN"].encode("utf-8")
        if not secrets.compare_digest(provided, expected):
            return jsonify({"error": "invalid pairing token"}), 401
        return None

    @app.post("/api/agents/register")
    def register_agent():
        rejection = require_pair_token()
        if rejection is not None:
            return rejection
        payload = request.get_json(silent=True) or {}
        name = payload.get("name")
        if not isinstance(name, str) or not name.strip():
            return jsonify({"error": "name is required"}), 400
        name = name.strip()
        now = db.utc_now()
        outcome = db.register_agent(
            app.config["DATABASE"], name, now, MAX_AGENTS
        )
        if outcome == "capped":
            return (
                jsonify({"error": "agent cap reached", "limit": MAX_AGENTS}),
                409,
            )
        status = 201 if outcome == "created" else 200
        return jsonify({"agent": {"name": name, "registered_at": now}}), status

    @app.get("/api/agents")
    def list_agents():
        return jsonify({"agents": db.list_agents(app.config["DATABASE"])})

    @app.get("/api/agents/<agent>/commands")
    def poll_commands(agent):
        """Long-poll endpoint the client agent calls; delivers its oldest
        pending command once, claiming it so no other poller can take it."""
        rejection = require_pair_token()
        if rejection is not None:
            return rejection
        if not db.agent_exists(app.config["DATABASE"], agent):
            return jsonify({"error": "agent is not registered", "agent": agent}), 404

        wait = min(
            max(request.args.get("wait", 0, type=float) or 0, 0),
            MAX_POLL_WAIT_SECONDS,
        )
        deadline = time.monotonic() + wait
        while True:
            row = db.claim_command(app.config["DATABASE"], agent)
            if row is not None:
                return jsonify({"command": _command_payload(row)}), 200
            if time.monotonic() >= deadline:
                return jsonify({"command": None}), 200
            time.sleep(POLL_INTERVAL_SECONDS)

    def _command_payload(row):
        return {
            "id": row["id"],
            "agent": row["agent"],
            "server": row["server"],
            "port": app.config["SERVER_PORTS"].get(row["server"]),
            "protocol": row["protocol"],
            "duration_seconds": row["duration_seconds"],
        }

    @app.get("/api/servers")
    def list_servers():
        """Dashboard-facing: the triggerable iPerf3 servers, so the UI can
        populate its server picker without guessing the configured names."""
        return jsonify({"servers": sorted(app.config["SERVER_PORTS"])})

    @app.post("/api/tests/trigger")
    def trigger_test():
        """Dashboard-facing (open on the trusted LAN): queue a Test for an
        agent to run against one of the hub's iPerf3 servers."""
        payload = request.get_json(silent=True) or {}
        agent = payload.get("agent")
        if not isinstance(agent, str) or not agent.strip():
            return jsonify({"error": "agent is required"}), 400
        agent = agent.strip()
        if not db.agent_exists(app.config["DATABASE"], agent):
            return jsonify({"error": "agent is not registered", "agent": agent}), 404
        server = payload.get("server")
        if server not in app.config["SERVER_PORTS"]:
            return (
                jsonify(
                    {
                        "error": "unknown server",
                        "servers": sorted(app.config["SERVER_PORTS"]),
                    }
                ),
                400,
            )
        protocol = str(payload.get("protocol", "")).strip().lower()
        if protocol not in ("tcp", "udp"):
            return jsonify({"error": "protocol must be tcp or udp"}), 400
        try:
            duration = float(payload["duration_seconds"])
        except (TypeError, ValueError, KeyError):
            return jsonify({"error": "duration_seconds must be a number"}), 400
        if duration <= 0:
            return jsonify({"error": "duration_seconds must be > 0"}), 400

        test_id = db.insert_test(
            app.config["DATABASE"],
            {
                "agent": agent,
                "server": server,
                "protocol": protocol,
                "duration_seconds": duration,
                "timestamp": None,
                "client_mbps": None,
                "server_mbps": None,
                "status": "pending",
            },
        )
        return jsonify({"test": db.get_test(app.config["DATABASE"], test_id)}), 201

    @app.post("/api/tests/results")
    def submit_result():
        rejection = require_pair_token()
        if rejection is not None:
            return rejection
        payload = request.get_json(silent=True) or {}
        missing = [
            field
            for field in REQUIRED_RESULT_FIELDS
            if payload.get(field) is None
        ]
        if missing:
            return jsonify({"error": "missing fields", "fields": missing}), 400
        try:
            duration = float(payload["duration_seconds"])
            client_mbps = float(payload["client_mbps"])
        except (TypeError, ValueError):
            return jsonify({"error": "duration_seconds and client_mbps must be numbers"}), 400
        if duration <= 0 or client_mbps < 0:
            return jsonify({"error": "duration_seconds must be > 0 and client_mbps >= 0"}), 400
        protocol = str(payload["protocol"]).strip().lower()
        if protocol not in ("tcp", "udp"):
            return jsonify({"error": "protocol must be tcp or udp"}), 400
        timestamp = payload.get("timestamp")
        if timestamp is not None and parse_timestamp(timestamp) is None:
            return jsonify({"error": "timestamp must be ISO-8601"}), 400
        timestamp = timestamp or db.utc_now()
        agent = payload["agent"]
        if not db.agent_exists(app.config["DATABASE"], agent):
            return jsonify({"error": "agent is not registered", "agent": agent}), 404

        test_id = payload.get("test_id")
        if test_id is not None:
            # Result for a triggered command: complete that row instead of
            # inserting a new one. Ownership and unfinished status are
            # enforced by complete_test.
            try:
                test_id = int(test_id)
            except (TypeError, ValueError):
                return jsonify({"error": "test_id must be a number"}), 400
            completed = db.complete_test(
                app.config["DATABASE"],
                test_id,
                agent,
                client_mbps,
                duration,
                timestamp,
            )
            if completed is None:
                return (
                    jsonify({"error": "no pending test for this agent", "test_id": test_id}),
                    404,
                )
            return jsonify({"test": completed}), 200

        test_id = db.insert_test(
            app.config["DATABASE"],
            {
                "agent": agent,
                "server": payload["server"],
                "protocol": protocol,
                "duration_seconds": duration,
                "timestamp": timestamp,
                "client_mbps": client_mbps,
                "server_mbps": None,
                "status": "completed",
            },
        )
        return jsonify({"test": db.get_test(app.config["DATABASE"], test_id)}), 201

    @app.post("/api/tests/<int:test_id>/fail")
    def fail_command(test_id):
        """The agent reports that a claimed Test could not be run (iPerf3
        failure, unreachable server), so the command is recorded as failed
        instead of being silently abandoned."""
        rejection = require_pair_token()
        if rejection is not None:
            return rejection
        payload = request.get_json(silent=True) or {}
        agent = payload.get("agent")
        if not isinstance(agent, str) or not agent.strip():
            return jsonify({"error": "agent is required"}), 400
        failed = db.fail_test(app.config["DATABASE"], test_id, agent.strip())
        if failed is None:
            return (
                jsonify({"error": "no unfinished test for this agent", "test_id": test_id}),
                404,
            )
        return jsonify({"test": failed}), 200

    @app.get("/api/tests")
    def list_tests():
        limit = request.args.get("limit", 200, type=int)
        return jsonify({"tests": db.list_tests(app.config["DATABASE"], limit)})

    @app.get("/api/comparisons/server-client")
    def server_client_comparison():
        """Dashboard-facing: server-side vs client-side throughput for the
        same Test (open on the trusted LAN)."""
        return jsonify(
            {"comparisons": db.server_client_comparisons(app.config["DATABASE"])}
        )

    @app.get("/api/comparisons/agents")
    def agent_comparison():
        """Dashboard-facing: client agents side by side with per-agent
        client-side aggregates (open on the trusted LAN)."""
        return jsonify(
            {"comparisons": db.agent_comparisons(app.config["DATABASE"])}
        )

    @app.get("/api/comparisons/timeline")
    def timeline_comparison():
        """Dashboard-facing: Tests over time for one client agent or one
        iPerf3 server (open on the trusted LAN). Exactly one filter."""
        agent = request.args.get("agent")
        server = request.args.get("server")
        if bool(agent) == bool(server):
            return jsonify({"error": "provide exactly one of agent or server"}), 400
        return jsonify(
            {
                "comparisons": db.timeline_comparisons(
                    app.config["DATABASE"], agent=agent, server=server
                )
            }
        )

    @app.get("/")
    def index():
        return send_from_directory(app.config["FRONTEND_DIR"], "index.html")

    @app.get("/<path:filename>")
    def frontend_files(filename):
        return send_from_directory(app.config["FRONTEND_DIR"], filename)

    return app


def start_log_watcher(app):
    """Watch iPerf3 server container logs and feed them through ingestion."""
    containers = [
        name.strip()
        for name in os.environ.get("IPERF_CONTAINERS", "").split(",")
        if name.strip()
    ]
    if not containers:
        return None

    def ingest(server, obj):
        ingest_iperf_json(server, obj, app.config["DATABASE"])

    from logwatch import watch_container_logs

    thread = threading.Thread(
        target=watch_container_logs,
        args=(containers, ingest),
        daemon=True,
    )
    thread.start()
    return thread


if __name__ == "__main__":
    app = create_app()
    if os.environ.get("RUN_LOG_WATCHER", "0") == "1":
        start_log_watcher(app)
    app.run(host="0.0.0.0", port=int(os.environ.get("PORT", "8090")))