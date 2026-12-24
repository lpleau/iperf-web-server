# Distributed iPerf Network-Testing Platform

One Raspberry Pi **hub** co-locates iPerf3 server(s), a SQLite-backed **collector**, and a mobile PWA dashboard. Up to four Linux **client agents** register with the collector and run iPerf3 tests on demand. Tests are triggered from the dashboard; results flow back over a polling channel that opens no inbound ports on client devices. The hub is discoverable on the LAN as `iperfserver.local`.

Spec: issue #1 · architecture decision: `docs/adr/0001` · vocabulary: `GLOSSARY.md`

## What it does

- The dashboard triggers Tests — pick agent, server, protocol, and duration (TCP default, 10s default).
- Client agents long-poll the collector for commands, run `iperf3 -c` against the hub, and report client-side throughput plus their device identity.
- The collector stores every Test in SQLite and ingests server-side results from the iPerf3 servers' JSON logs — the servers push nothing.
- The PWA (installable to the phone home screen) shows Test history, live progress during a running test, and three comparison views: server-vs-client for the same Test, client agents side by side, and per-device/server timelines over time.
- Access is open on the trusted LAN; the collector API enforces the pairing token on every agent endpoint.

## Project structure

```text
.
├── hub              # Docker Compose stack, provisioning, collector service
├── client-agent     # Linux daemon: install.sh + systemd service
├── frontend         # PWA served by the collector
├── docs/adr         # architecture decision records
├── GLOSSARY.md      # canonical vocabulary: hub, collector, client agent, Test
└── AGENTS.md
```

## Get started

### 1. Provision the hub

On a fresh Raspberry Pi OS, from a checkout of this repo:

```sh
cd hub
./provision.sh
```

Installs Docker + Avahi, announces the hub as `iperfserver.local`, and brings up the stack (collector + iPerf3 server(s) + frontend). The script verifies the collector answers and the name resolves. See `hub/README.md` for the optional second iPerf3 server and `.env` configuration.

Dashboard: `http://iperfserver.local:8090`

### 2. Install client agents

On each Linux client device (the hub accepts at most 4):

```sh
cd client-agent
./install.sh http://iperfserver.local:8090 <agent-name> <pair-token>
```

The pairing token is `PAIR_TOKEN` from `hub/.env`, or — when that is empty — the token the collector generates at startup, printed in `docker logs collector` on the hub.

### 3. Trigger Tests

Open the dashboard, choose agent, server, protocol, and duration, and trigger. History and the comparison views accumulate from the Tests you actually run — nothing is scheduled or background.

## Ports

| Service | Host port |
|---|---:|
| `iperf3-server-1` | 5201 |
| `iperf3-server-2` (optional, `second-server` profile) | 5202 |
| `collector` (dashboard + API) | 8090 |

## Interpreting results

These comparison notes remain valid guidance for the platform's server-vs-client view:

For a normal test (`iperf3 -c <hub> -p 5201`), the server side reports its **receiver** view and the client side reports its **receiver** view; for a reverse test (`-R`), the server side reports **sender** and the client side still reports its **receiver**. Small differences can remain because the server and client each report their own view of the test. The dashboard's Compare view surfaces both ends of the same Test side by side, so you no longer have to correlate client logs by hand.

## Legacy stack

The single-host dashboard and its Docker-stats live-speed proxy are retired per `docs/adr/0001` — dropped rather than migrated, and removed from this repo. `hub/README.md` documents tearing the old stack down on an existing Pi.

## Security note

The dashboard is open on the trusted LAN — no login by design. The collector API enforces the pairing token on agent endpoints (registration, command poll, result submission, fail reports); dashboard-facing reads and the trigger stay open. The collector container mounts the Docker socket read-only so its log watcher can read the iPerf3 servers' JSON logs. Do not expose the hub to the public internet.

## Troubleshooting

- **Dashboard shows a server but no completed Tests** — the server containers must run with `iperf3 -s --json --forceflush` (the stack does); run a new Test after (re)creating containers.
- **Server-side number missing from a Test** — check `docker logs collector` for log-watch errors; the watcher needs the Docker socket mount and the server container to exist.
- **`iperfserver.local` does not resolve** — on the hub: `systemctl status avahi-daemon`, then re-run `hub/provision.sh`.
- **Port already in use** — change the published port in `hub/docker-compose.yaml`.