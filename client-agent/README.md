# Client agent

The lightweight Linux daemon installed on client devices around the network:
it registers with the collector using the shared pairing token, long-polls for
test commands (no inbound ports opened on this device), runs `iperf3 -c`
against the hub when commanded, and submits its client-side throughput back.

Stdlib-only Python 3 — on Raspberry Pi OS / Debian the only dependency is
`iperf3` itself, which the install script puts in place.

## Install

On the client device, from a checkout of this repo:

```sh
cd client-agent
./install.sh http://iperfserver.local:8090 <agent-name> <pair-token>
```

- `<agent-name>` is this device's identity in Test history (e.g. `living-room`);
  the hub accepts at most **4** agents, a fifth registration is rejected.
- `<pair-token>` is the hub's `PAIR_TOKEN` — when unset on the hub, the
  collector generates one and prints it in `docker logs collector`.

The script installs iperf3, copies `agent.py`/`iperf.py` to `/opt/iperf-agent`,
writes `/etc/iperf-agent.env` (root-owned, mode 0600), and enables the
`iperf-agent` systemd service. The hub host for iPerf3 is derived from
`COLLECTOR_URL`, so no separate host configuration is needed.

## Operation

- The agent registers on every cycle (registration is idempotent), then
  long-polls `/api/agents/<name>/commands` with `wait=30`.
- On a command it runs `iperf3 -c <hub> -p <port> -t <duration> -J` (plus `-u`
  for UDP), reads client-side throughput from `sum_received`, and submits the
  result against the command's test id.
- Failures are logged to journald and retried; a rejected pairing token is
  fatal to the process (systemd restarts it with backoff — fix the token in
  `/etc/iperf-agent.env`).
- If the agent dies mid-Test, the command row stays `in_progress` in history
  until a new result completes it; re-triggering creates a fresh Test.

## Files

- `agent.py` — the daemon (register / long-poll / submit loop)
- `iperf.py` — iPerf3 invocation + client-side throughput parsing
- `install.sh`, `iperf-agent.service` — Linux setup
- `tests/` — parsing/argument tests plus an end-to-end loop test that drives
  a real collector over HTTP with a simulated runner