# Hub

Everything that runs on the hub: the iPerf3 server(s), the collector (which also serves the PWA frontend), and the provisioning that ties them together.

## Provision

On a fresh Raspberry Pi OS, from a checkout of this repo:

```sh
cd hub
./provision.sh
```

The script installs Docker and Avahi, names the host `iperfserver` so the hub is discoverable on the LAN as `iperfserver.local`, copies `.env.example` to `.env` when no `.env` exists, and brings up the Docker Compose stack. It finishes by verifying the collector answers and that `iperfserver.local` resolves.

Dashboard: `http://iperfserver.local:8090` — open on the trusted LAN; the collector enforces the pairing token on agent endpoints.

## Stack

| Service | Role | Host port |
|---|---|---:|
| `iperf3-server-1` | iPerf3 server, JSON logs | 5201 |
| `iperf3-server-2` | optional second server (`second-server` profile) | 5202 |
| `collector` | Test history, agent pairing, serves the frontend | 8090 |

The frontend is served by the collector itself — one service, same-origin API + PWA.

Server count is configurable, 1–2 per the spec: server-1 always runs; server-2 is opt-in:

```sh
docker compose --profile second-server up -d --build iperf3-server-2
```

Then keep `IPERF_CONTAINERS` / `SERVER_PORTS` in `hub/.env` in sync with the servers actually running (see `.env.example`).

## Configuration

`hub/.env` (created from `.env.example`; never commit it):

- `PAIR_TOKEN` — shared pairing token. Empty → the collector generates one at startup and prints it in `docker logs collector`.
- `IPERF_CONTAINERS` — containers whose JSON logs the collector ingests for server-side results.
- `SERVER_PORTS` — triggerable server name → host port map.

After editing `.env`, recreate the collector so the new values take effect:
`docker compose up -d collector`.

Test history persists in `hub/collector-data/` (SQLite, survives restarts).

## Files

- `provision.sh` — one-command Pi provisioning (Docker + Avahi + stack)
- `docker-compose.yaml` — the hub stack
- `.env.example` — stack configuration template
- `collector/` — the collector service (see `collector/README.md`)

## Legacy dashboard retirement

The single-host stack — the `iperf-dashboard` Flask app with its Docker-stats live-speed proxy, plus the dozzle log viewer — is retired per `docs/adr/0001`: removed from the repo and from the compose stack. On an existing Pi still running it, tear it down once the new hub is proven:

```sh
docker rm -f iperf-dashboard logs-web
rm -rf <old-checkout>/hub/iperf-dashboard-data
```