#!/usr/bin/env sh
# Provision the hub on a fresh Raspberry Pi OS: install Docker + Avahi,
# announce the hub on the LAN as iperfserver.local, and bring up the
# Docker Compose stack (collector + iPerf3 server(s) + served frontend).
#
# Usage:
#   ./provision.sh          (run as a normal user; uses sudo as needed)
#
# The stack comes up with one iPerf3 server; see hub/.env.example for the
# optional second-server profile.
set -eu

SCRIPT_DIR=$(cd "$(dirname "$0")" && pwd)
HUB_HOSTNAME=iperfserver

sudo apt-get update
sudo apt-get install -y ca-certificates curl gnupg lsb-release

# Docker's official apt repo. Stock Raspberry Pi OS / Debian ships docker.io
# without the Docker Compose plugin, and the stack uses `docker compose`
# (v2), so provision from download.docker.com per Docker's Debian docs.
sudo install -m 0755 -d /etc/apt/keyrings
curl -fsSL https://download.docker.com/linux/debian/gpg |
    sudo gpg --dearmor -o /etc/apt/keyrings/docker.gpg
echo "deb [arch=$(dpkg --print-architecture) signed-by=/etc/apt/keyrings/docker.gpg] https://download.docker.com/linux/debian $(lsb_release -cs) stable" |
    sudo tee /etc/apt/sources.list.d/docker.list >/dev/null

sudo apt-get update
sudo apt-get install -y docker-ce docker-ce-cli containerd.io docker-compose-plugin avahi-daemon avahi-utils nss-mdns

# Avahi announces the system hostname, so naming the host iperfserver is
# what makes the hub reachable as iperfserver.local on the LAN.
sudo hostnamectl set-hostname "$HUB_HOSTNAME"
if ! grep -q "127.0.1.1[[:space:]]*$HUB_HOSTNAME" /etc/hosts; then
    echo "127.0.1.1 $HUB_HOSTNAME" | sudo tee -a /etc/hosts >/dev/null
fi
sudo systemctl enable --now avahi-daemon

# The stack reads hub/.env for the pairing token and server configuration;
# never overwrite an existing .env.
if [ ! -f "$SCRIPT_DIR/.env" ]; then
    cp "$SCRIPT_DIR/.env.example" "$SCRIPT_DIR/.env"
    echo "created $SCRIPT_DIR/.env from .env.example"
fi

sudo docker compose --project-directory "$SCRIPT_DIR" up -d --build

# Wait for the collector, then confirm the platform answers.
collector_up=""
i=0
while [ "$i" -lt 15 ]; do
    if curl -fsS "http://localhost:8090/api/servers" >/dev/null 2>&1; then
        collector_up=1
        break
    fi
    i=$((i + 1))
    sleep 2
done
if [ -z "$collector_up" ]; then
    echo "collector did not come up; check: sudo docker logs collector" >&2
    exit 1
fi

# Confirm LAN discovery actually works before calling this provisioned.
resolved=""
i=0
while [ "$i" -lt 5 ]; do
    if getent hosts "$HUB_HOSTNAME.local" >/dev/null 2>&1; then
        resolved=1
        break
    fi
    i=$((i + 1))
    sleep 2
done
if [ -z "$resolved" ]; then
    echo "$HUB_HOSTNAME.local did not resolve; check: systemctl status avahi-daemon" >&2
    exit 1
fi

echo
echo "hub is provisioned: http://$HUB_HOSTNAME.local:8090"
token_line=$(sudo docker logs collector 2>&1 | grep "generated token" || true)
if [ -n "$token_line" ]; then
    echo "$token_line"
    echo "use that token in client-agent/install.sh (or set PAIR_TOKEN in hub/.env)"
else
    echo "PAIR_TOKEN is set in hub/.env; client agents pair with that token"
fi
echo
echo "Next: install client agents on each client device (from a checkout):"
echo "  cd client-agent && ./install.sh http://$HUB_HOSTNAME.local:8090 <agent-name> <pair-token>"
echo "Optional second iPerf3 server:"
echo "  sudo docker compose --project-directory $SCRIPT_DIR --profile second-server up -d --build iperf3-server-2"
echo "  then sync IPERF_CONTAINERS/SERVER_PORTS in hub/.env (see .env.example)"