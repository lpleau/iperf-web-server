# Frontend

The responsive PWA dashboard served by the collector: dark, card-based, mobile-first, with a single throughput accent color, installable to the phone home screen. Polls the collector (~2s) so results appear without a reload.

Viewers trigger Tests on demand from the "Run a test" card — pick a client
agent, an iPerf3 server, a protocol (TCP default, UDP optional) and a duration
(default 10s). The trigger endpoint is open on the trusted LAN; the agent
endpoints stay pairing-token-gated. History cards show live state — queued,
running, completed, failed — plus server-side and client-side throughput once
a result exists. Server picker contents come from `GET /api/servers`; tests
are never scheduled or run in the background anywhere in the stack.

Served by the collector from this directory (`FRONTEND_DIR`). Icons are generated with `python frontend/icons/make_icons.py`.