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

- `POST /api/agents/register` — agent registration (pairing token required, header `X-Pair-Token`)
- `POST /api/tests/results` — submit a completed client-agent Test (pairing token required)
- `GET /api/tests` — Test history (open on the trusted LAN)
- `GET /api/agents` — registered client agents (open on the trusted LAN)
- `/` — the PWA frontend

## Tests

The seam suite boots the collector against a temporary SQLite database and drives it over HTTP as both consumers (simulated client agent, simulated dashboard):

```bash
python -m pytest hub/collector/tests
```

Server-side log ingestion is covered with fixture iPerf3 JSON logs (`tests/fixtures/`), fed through the ingestion path rather than a second seam.