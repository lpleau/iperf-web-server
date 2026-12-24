# Hub

Everything that runs on the hub: the iPerf3 server(s), the collector, and the served frontend.

- `docker-compose.yaml` — the current single-host stack (legacy; replaced by the distributed hub stack in #7)
- `legacy-dashboard/` — the existing Flask dashboard (retired in #7)
- `collector/` — the collector service (built from #3 onward)

Canonical vocabulary lives in `GLOSSARY.md` (hub, collector, client agent, Test); the architecture decision is `docs/adr/0001`.
