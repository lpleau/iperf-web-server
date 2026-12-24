import os
import secrets
import threading

from flask import Flask, jsonify, request, send_from_directory

import db
from ingestion import ingest_iperf_json, parse_timestamp

DEFAULT_FRONTEND_DIR = os.path.abspath(
    os.path.join(os.path.dirname(__file__), "..", "..", "frontend")
)

REQUIRED_RESULT_FIELDS = ("agent", "server", "protocol", "duration_seconds", "client_mbps")


def create_app(database=None, pair_token=None, frontend_dir=None):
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
        outcome = db.register_agent(app.config["DATABASE"], name, now)
        status = 201 if outcome == "created" else 200
        return jsonify({"agent": {"name": name, "registered_at": now}}), status

    @app.get("/api/agents")
    def list_agents():
        return jsonify({"agents": db.list_agents(app.config["DATABASE"])})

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

    @app.get("/api/tests")
    def list_tests():
        limit = request.args.get("limit", 200, type=int)
        return jsonify({"tests": db.list_tests(app.config["DATABASE"], limit)})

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