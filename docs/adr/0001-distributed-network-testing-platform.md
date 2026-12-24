# Distributed hub–collector–client-agent architecture

The dashboard moves from a single-host Docker-stats monitor to a distributed network-testing platform. One Raspberry Pi hub co-locates the iPerf3 server(s), a SQLite-backed collector, and the dashboard; up to four client agents register with the collector and report throughput on demand, and results stream to a responsive PWA. The hub is discoverable on the LAN as `iperfserver.local` via Avahi, and the repo is reshaped into a role-directory monorepo (`hub/`, `client-agent/`, `frontend/`).

## Considered Options

- Tests are **on-demand** (triggered from the dashboard), not scheduled/background — history accumulates only from tests actually run.
- Agents communicate over a **polling/long-poll HTTP channel** with a shared pairing token, so client devices need no open inbound ports.
- iPerf3 stays **in Docker** on the hub; the collector reads its JSON logs for server-side results, and the old Docker-network-stats "live speed" proxy is dropped.

## Consequences

- SQLite on the hub is the single source of history. A second hub can be added later without a redesign, but cross-hub aggregation is out of scope for now.
- Because tests are on-demand, the platform shows what was tested, not continuous monitoring — "intelligent" always-on monitoring (north star c) is deferred.
- Client agents supply real client-side throughput, replacing the Docker network-counter proxy that today's dashboard uses for "live" speeds.