import sqlite3
from contextlib import contextmanager
from datetime import datetime, timezone

# tests.timestamp stays NULL until a Test completes: triggered commands are
# pending rows with no measurement yet.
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
    timestamp TEXT,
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


def register_agent(database, name, registered_at, max_agents):
    """Register a new agent up to max_agents, or refresh an existing one.

    The cap check and the insert happen as one INSERT ... SELECT statement,
    atomic in a single transaction, so concurrent new registrations cannot
    together push the hub past its cap. Returns "created", "updated", or
    "capped".
    """
    with connection(database) as conn:
        cursor = conn.execute(
            """
            INSERT INTO agents (name, registered_at)
            SELECT ?, ?
            WHERE NOT EXISTS (SELECT 1 FROM agents WHERE name = ?)
              AND (SELECT COUNT(*) FROM agents) < ?
            """,
            (name, registered_at, name, max_agents),
        )
        if cursor.rowcount:
            conn.commit()
            return "created"
        row = conn.execute(
            "SELECT name FROM agents WHERE name = ?", (name,)
        ).fetchone()
        if row is not None:
            conn.execute(
                "UPDATE agents SET registered_at = ? WHERE name = ?",
                (registered_at, name),
            )
            conn.commit()
            return "updated"
        return "capped"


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
                payload.get("timestamp"),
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
    In-progress rows are included: the server's log line can land before the
    client agent submits its result.
    """
    if duration_seconds is None:
        return []
    with connection(database) as conn:
        rows = conn.execute(
            """
            SELECT * FROM tests
            WHERE server = ? AND protocol = ?
              AND server_mbps IS NULL AND status IN ('in_progress', 'completed')
              AND duration_seconds IS NOT NULL
              AND ABS(duration_seconds - ?) <= ?
            ORDER BY id DESC
            """,
            (server, protocol, duration_seconds, DURATION_TOLERANCE_SECONDS),
        ).fetchall()
        return [dict(row) for row in rows]


def fail_test(database, test_id, agent):
    """Mark a claimed Test as failed.

    Returns the updated row, or None when the row is missing, belongs to
    another agent, or is already finished — a failed Test stays visible in
    history instead of the command being silently abandoned.
    """
    with connection(database) as conn:
        cursor = conn.execute(
            """
            UPDATE tests SET status = 'failed'
            WHERE id = ? AND agent = ? AND status IN ('pending', 'in_progress')
            """,
            (test_id, agent),
        )
        if cursor.rowcount == 0:
            return None
        conn.commit()
        row = conn.execute("SELECT * FROM tests WHERE id = ?", (test_id,)).fetchone()
        return dict(row)


def claim_command(database, agent):
    """Hand the agent its oldest pending command, marked in_progress.

    Returns the claimed row, or None when nothing is pending (or another
    poller claimed it first — the status guard makes claiming atomic).
    """
    with connection(database) as conn:
        row = conn.execute(
            """
            SELECT * FROM tests
            WHERE agent = ? AND status = 'pending'
            ORDER BY id ASC LIMIT 1
            """,
            (agent,),
        ).fetchone()
        if row is None:
            return None
        cursor = conn.execute(
            "UPDATE tests SET status = 'in_progress' WHERE id = ? AND status = 'pending'",
            (row["id"],),
        )
        if cursor.rowcount == 0:
            return None
        conn.commit()
        return dict(row)


def complete_test(database, test_id, agent, client_mbps, duration_seconds, timestamp):
    """Complete a triggered command row.

    Returns the updated row, or None when the row is missing, belongs to
    another agent, or is already finished.
    """
    with connection(database) as conn:
        cursor = conn.execute(
            """
            UPDATE tests
            SET client_mbps = ?, duration_seconds = ?, timestamp = ?,
                status = 'completed'
            WHERE id = ? AND agent = ? AND status IN ('pending', 'in_progress')
            """,
            (client_mbps, duration_seconds, timestamp, test_id, agent),
        )
        if cursor.rowcount == 0:
            return None
        conn.commit()
        row = conn.execute(
            "SELECT * FROM tests WHERE id = ?", (test_id,)
        ).fetchone()
        return dict(row)