import sqlite3
from datetime import datetime, timezone

SCHEMA = """
CREATE TABLE IF NOT EXISTS agents (
    name TEXT PRIMARY KEY,
    registered_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS tests (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    agent TEXT,
    server TEXT NOT NULL,
    protocol TEXT NOT NULL,
    duration_seconds REAL,
    timestamp TEXT NOT NULL,
    client_mbps REAL,
    server_mbps REAL,
    status TEXT NOT NULL DEFAULT 'completed',
    created_at TEXT NOT NULL
);
"""


def utc_now():
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def _connect(database):
    conn = sqlite3.connect(str(database))
    conn.row_factory = sqlite3.Row
    return conn


def init_db(database):
    conn = _connect(database)
    try:
        conn.executescript(SCHEMA)
        conn.commit()
    finally:
        conn.close()


def agent_exists(database, name):
    conn = _connect(database)
    try:
        row = conn.execute(
            "SELECT name FROM agents WHERE name = ?", (name,)
        ).fetchone()
        return row is not None
    finally:
        conn.close()


def insert_agent(database, name, registered_at):
    conn = _connect(database)
    try:
        conn.execute(
            "INSERT INTO agents (name, registered_at) VALUES (?, ?)",
            (name, registered_at),
        )
        conn.commit()
    finally:
        conn.close()


def update_agent(database, name, registered_at):
    conn = _connect(database)
    try:
        conn.execute(
            "UPDATE agents SET registered_at = ? WHERE name = ?",
            (registered_at, name),
        )
        conn.commit()
    finally:
        conn.close()


def list_agents(database):
    conn = _connect(database)
    try:
        rows = conn.execute(
            "SELECT name, registered_at FROM agents ORDER BY name"
        ).fetchall()
        return [dict(row) for row in rows]
    finally:
        conn.close()


def insert_test(database, payload):
    conn = _connect(database)
    try:
        cursor = conn.execute(
            """
            INSERT INTO tests
                (agent, server, protocol, duration_seconds, timestamp,
                 client_mbps, server_mbps, status, created_at)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                payload.get("agent"),
                payload["server"],
                payload["protocol"],
                payload.get("duration_seconds"),
                payload["timestamp"],
                payload.get("client_mbps"),
                payload.get("server_mbps"),
                payload.get("status", "completed"),
                utc_now(),
            ),
        )
        conn.commit()
        return cursor.lastrowid
    finally:
        conn.close()


def list_tests(database, limit=200):
    conn = _connect(database)
    try:
        rows = conn.execute(
            "SELECT * FROM tests ORDER BY id DESC LIMIT ?", (limit,)
        ).fetchall()
        return [dict(row) for row in rows]
    finally:
        conn.close()


def get_test(database, test_id):
    conn = _connect(database)
    try:
        row = conn.execute("SELECT * FROM tests WHERE id = ?", (test_id,)).fetchone()
        return dict(row) if row else None
    finally:
        conn.close()


def update_test_server_mbps(database, test_id, server_mbps):
    conn = _connect(database)
    try:
        conn.execute(
            "UPDATE tests SET server_mbps = ? WHERE id = ?",
            (server_mbps, test_id),
        )
        conn.commit()
    finally:
        conn.close()


def pending_server_results(database, server, protocol):
    """Client-side Tests still waiting for a server-side number."""
    conn = _connect(database)
    try:
        rows = conn.execute(
            """
            SELECT * FROM tests
            WHERE server = ? AND protocol = ?
              AND server_mbps IS NULL AND status = 'completed'
            ORDER BY id DESC
            """,
            (server, protocol),
        ).fetchall()
        return [dict(row) for row in rows]
    finally:
        conn.close()