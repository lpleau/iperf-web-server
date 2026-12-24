import sqlite3
from contextlib import contextmanager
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

# Client-side Tests are correlated with server-side results whose durations
# are within this many seconds.
DURATION_TOLERANCE_SECONDS = 1.0


def utc_now():
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


@contextmanager
def connection(database):
    conn = sqlite3.connect(str(database))
    conn.row_factory = sqlite3.Row
    try:
        yield conn
    finally:
        conn.close()


def init_db(database):
    with connection(database) as conn:
        conn.executescript(SCHEMA)
        conn.commit()


def register_agent(database, name, registered_at):
    """Register or re-register an agent; returns "created" or "updated".

    Insert-then-update makes registration safe under concurrent same-name
    registrations: the losing racer falls through to the update path.
    """
    with connection(database) as conn:
        try:
            conn.execute(
                "INSERT INTO agents (name, registered_at) VALUES (?, ?)",
                (name, registered_at),
            )
            conn.commit()
            return "created"
        except sqlite3.IntegrityError:
            conn.execute(
                "UPDATE agents SET registered_at = ? WHERE name = ?",
                (registered_at, name),
            )
            conn.commit()
            return "updated"


def agent_exists(database, name):
    with connection(database) as conn:
        row = conn.execute(
            "SELECT name FROM agents WHERE name = ?", (name,)
        ).fetchone()
        return row is not None


def list_agents(database):
    with connection(database) as conn:
        rows = conn.execute(
            "SELECT name, registered_at FROM agents ORDER BY name"
        ).fetchall()
        return [dict(row) for row in rows]


def insert_test(database, payload):
    with connection(database) as conn:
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


def list_tests(database, limit=200):
    with connection(database) as conn:
        rows = conn.execute(
            "SELECT * FROM tests ORDER BY id DESC LIMIT ?", (limit,)
        ).fetchall()
        return [dict(row) for row in rows]


def get_test(database, test_id):
    with connection(database) as conn:
        row = conn.execute("SELECT * FROM tests WHERE id = ?", (test_id,)).fetchone()
        return dict(row) if row else None


def update_test_server_mbps(database, test_id, server_mbps):
    with connection(database) as conn:
        conn.execute(
            "UPDATE tests SET server_mbps = ? WHERE id = ?",
            (server_mbps, test_id),
        )
        conn.commit()


def pending_server_results(database, server, protocol, duration_seconds):
    """Client-side Tests still waiting for a server-side number.

    Candidates must match on server, protocol, and duration so concurrent
    Tests on one server are not crossed. iPerf3 logs carry no Test id, so
    duration plus the caller's time window is the best available correlation.
    """
    if duration_seconds is None:
        return []
    with connection(database) as conn:
        rows = conn.execute(
            """
            SELECT * FROM tests
            WHERE server = ? AND protocol = ?
              AND server_mbps IS NULL AND status = 'completed'
              AND duration_seconds IS NOT NULL
              AND ABS(duration_seconds - ?) <= ?
            ORDER BY id DESC
            """,
            (server, protocol, duration_seconds, DURATION_TOLERANCE_SECONDS),
        ).fetchall()
        return [dict(row) for row in rows]