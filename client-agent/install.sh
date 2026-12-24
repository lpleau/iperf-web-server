#!/usr/bin/env sh
# Install the client agent as a systemd service on Raspberry Pi OS / Debian.
#
# Usage:
#   ./install.sh <collector-url> <agent-name> <pair-token>
# Example:
#   ./install.sh http://iperfserver.local:8090 living-room <token-from-hub>
#
# The pairing token is printed by the hub's collector container logs
# (docker logs collector) when PAIR_TOKEN is unset there.
set -eu

SCRIPT_DIR=$(cd "$(dirname "$0")" && pwd)

COLLECTOR_URL="${1:?usage: install.sh <collector-url> <agent-name> <pair-token>}"
AGENT_NAME="${2:?usage: install.sh <collector-url> <agent-name> <pair-token>}"
PAIR_TOKEN="${3:?usage: install.sh <collector-url> <agent-name> <pair-token>}"

sudo apt-get update
sudo apt-get install -y iperf3

if ! id iperf-agent >/dev/null 2>&1; then
    sudo useradd --system --no-create-home iperf-agent
fi

sudo mkdir -p /opt/iperf-agent
sudo cp "$SCRIPT_DIR/agent.py" "$SCRIPT_DIR/iperf.py" /opt/iperf-agent/

printf 'COLLECTOR_URL=%s\nAGENT_NAME=%s\nPAIR_TOKEN=%s\n' \
    "$COLLECTOR_URL" "$AGENT_NAME" "$PAIR_TOKEN" |
    sudo tee /etc/iperf-agent.env >/dev/null
# systemd reads EnvironmentFile as root before dropping to User=iperf-agent,
# so root-owned 0600 is enough to protect the token.
sudo chmod 600 /etc/iperf-agent.env

sudo cp "$SCRIPT_DIR/iperf-agent.service" /etc/systemd/system/iperf-agent.service
sudo systemctl daemon-reload
sudo systemctl enable --now iperf-agent

status=$(systemctl is-active iperf-agent)
echo "iperf-agent installed: $status"
if [ "$status" != active ]; then
    echo "service failed to start; check: journalctl -u iperf-agent" >&2
    exit 1
fi