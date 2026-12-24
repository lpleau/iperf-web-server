# Collector

The central service on the hub: receives Test reports from client agents, stores Test history in SQLite, ingests server-side results from the iPerf3 servers' JSON logs, and serves the frontend.

## Run

From the `hub/` directory (Docker Compose service `collector`, port 8090):

```bash
docker compose up -d --build collector
```

Or directly against a local database:

```bash
python app.py   # DATA_FILE=/path/to/tests.db, PAIR_TOKEN=<token>
```

If `PAIR_TOKEN` is unset the collector generates one at startup and logs it. Set `PAIR_TOKEN` in `hub/.env` for a stable token.

## HTTP API

Agent endpoints require the pairing token (header `X-Pair-Token`); the
dashboard-facing reads and the trigger are open on the trusted LAN.

- `POST /api/agents/register` — agent registration (pairing token required)
- `GET /api/agents/<agent>/commands` — command long-poll (pairing token required)
- `POST /api/tests/results` — submit a completed client-agent Test (pairing token required)
- `POST /api/tests/<id>/fail` — report a Test the agent could not run (pairing token required)
- `POST /api/tests/trigger` — queue a new Test for a client agent (open)
- `GET /api/tests` — Test history (open)
- `GET /api/agents` — registered client agents (open)
- `GET /api/servers` — the configured triggerable iPerf3 servers (open)
- `GET /api/comparisons/server-client` — server-side vs client-side throughput per completed Test (open)
- `GET /api/comparisons/agents` — client agents side by side with per-agent aggregates (open)
- `GET /api/comparisons/timeline?agent=<name>|server=<name>` — Tests over time for one client agent or one iPerf3 server (open)
- `/` and `/<path:filename>` — the PWA frontend and its assets

## Tests

The seam suite boots the collector against a temporary SQLite database and drives it over HTTP as both consumers (simulated client agent, simulated dashboard):

```bash
python -m pytest hub/collector/tests
```

Server-side log ingestion is covered with fixture iPerf3 JSON logs (`tests/fixtures/`), fed through the ingestion path rather than a second seam.