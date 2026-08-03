```markdown
# iperf3 Docker Dashboard

A lightweight web dashboard for monitoring multiple Dockerized `iperf3` servers.

The dashboard shows:

- Live Docker network throughput per `iperf3` server
- RX/TX Mbps per container
- Last completed `iperf3` test parsed from `iperf3 --json` server logs
- Normal and reverse test detection
- Comparable Mbps values for easier comparison with client-side `iperf3` logs

---

## Screenshot

Save the screenshot below in your repository as:

```text
docs/screenshot.png
```

Then GitHub will render it here:

```markdown
![iperf3 Dashboard](docs/screenshot.png)
```

![iperf3 Dashboard](docs/screenshot.png)

---

## Project Structure

```text
.
├── docker-compose.yaml
├── iperf-dashboard
│   ├── Dockerfile
│   └── app.py
├── iperf-dashboard-data
│   └── last_iperf_results.json
└── docs
    └── screenshot.png
```

The `iperf-dashboard-data` directory is used to persist the last completed test results.

---

## Requirements

You need:

- Docker
- Docker Compose

Check that they are installed:

```bash
docker --version
docker compose version
```

---

## Download / Clone

Clone this repository:

```bash
git clone https://github.com/YOUR_USERNAME/YOUR_REPOSITORY.git
cd YOUR_REPOSITORY
```

Replace `YOUR_USERNAME/YOUR_REPOSITORY` with your actual GitHub repository path.

---

## Docker Compose Configuration

Example `docker-compose.yaml`:

```yaml
services:
  iperf3-server-1:
    image: networkstatic/iperf3
    container_name: iperf3-server-1
    command: ["-s", "--json", "--forceflush"]
    ports:
      - "5201:5201"

  iperf3-server-2:
    image: networkstatic/iperf3
    container_name: iperf3-server-2
    command: ["-s", "--json", "--forceflush"]
    ports:
      - "5202:5201"

  iperf3-server-3:
    image: networkstatic/iperf3
    container_name: iperf3-server-3
    command: ["-s", "--json", "--forceflush"]
    ports:
      - "5203:5201"

  iperf3-server-4:
    image: networkstatic/iperf3
    container_name: iperf3-server-4
    command: ["-s", "--json", "--forceflush"]
    ports:
      - "5204:5201"

  iperf-dashboard:
    build: ./iperf-dashboard
    container_name: iperf-dashboard
    ports:
      - "8080:8080"
    volumes:
      - /var/run/docker.sock:/var/run/docker.sock:ro
      - ./iperf-dashboard-data:/data
    environment:
      IPERF_CONTAINERS: "iperf3-server-1,iperf3-server-2,iperf3-server-3,iperf3-server-4"
      DATA_FILE: "/data/last_iperf_results.json"
    restart: unless-stopped
```

---

## Build and Launch

From the repository root, run:

```bash
docker compose up -d --build
```

This will start:

| Service | Host Port |
|---|---:|
| `iperf3-server-1` | `5201` |
| `iperf3-server-2` | `5202` |
| `iperf3-server-3` | `5203` |
| `iperf3-server-4` | `5204` |
| `iperf-dashboard` | `8080` |

---

## Open the Dashboard

Open your browser and go to:

```text
http://localhost:8080
```

Or, from another machine:

```text
http://YOUR_SERVER_IP:8080
```

---

## Run iperf3 Tests

### Normal upload test

This sends traffic from the client to the server.

```bash
iperf3 -c YOUR_SERVER_IP -p 5201 -t 10
```

In the dashboard, this will usually appear as:

```text
normal / server RX
```

Compare the dashboard's `Server Receiver Mbps` with the client-side `receiver` line.

---

### Reverse download test

This sends traffic from the server to the client.

```bash
iperf3 -c YOUR_SERVER_IP -p 5201 -R -t 10
```

In the dashboard, this will usually appear as:

```text
reverse / server TX
```

Compare the dashboard's `Server Sender Mbps` with the client-side `receiver` line.

---

## Example Tests Against All Servers

```bash
iperf3 -c YOUR_SERVER_IP -p 5201 -t 10
iperf3 -c YOUR_SERVER_IP -p 5202 -t 10
iperf3 -c YOUR_SERVER_IP -p 5203 -t 10
iperf3 -c YOUR_SERVER_IP -p 5204 -t 10
```

Reverse mode:

```bash
iperf3 -c YOUR_SERVER_IP -p 5201 -R -t 10
iperf3 -c YOUR_SERVER_IP -p 5202 -R -t 10
iperf3 -c YOUR_SERVER_IP -p 5203 -R -t 10
iperf3 -c YOUR_SERVER_IP -p 5204 -R -t 10
```

---

## Rebuild Only the Dashboard

If you change the dashboard code:

```bash
docker compose up -d --build iperf-dashboard
```

---

## Stop the Stack

```bash
docker compose down
```

To remove saved dashboard data as well:

```bash
docker compose down
rm -rf iperf-dashboard-data
```

---

## How It Works

The dashboard uses two data sources.

### Live Speeds

Live speeds are calculated from Docker container network counters.

These values are useful for real-time monitoring, but may not exactly match `iperf3` client logs because Docker stats can include container networking overhead.

### Last Completed Test

The last completed test is parsed from each `iperf3` server's JSON logs.

That is why each server is started with:

```bash
iperf3 -s --json --forceflush
```

These values should be much closer to actual `iperf3` results.

---

## Important Comparison Notes

For a normal test:

```bash
iperf3 -c YOUR_SERVER_IP -p 5201
```

Compare:

```text
Dashboard: Server Receiver Mbps
Client log: receiver
```

For a reverse test:

```bash
iperf3 -c YOUR_SERVER_IP -p 5201 -R
```

Compare:

```text
Dashboard: Server Sender Mbps
Client log: receiver
```

Small differences can still happen because the server and client each report their own view of the test.

---

## Configuration

The dashboard supports these environment variables:

| Variable | Default | Description |
|---|---|---|
| `IPERF_CONTAINERS` | `iperf3-server-1,iperf3-server-2,iperf3-server-3,iperf3-server-4` | Comma-separated list of container names to monitor |
| `DATA_FILE` | `/data/last_iperf_results.json` | Location where last completed test results are saved |

Example:

```yaml
environment:
  IPERF_CONTAINERS: "iperf3-server-1,iperf3-server-2"
  DATA_FILE: "/data/last_iperf_results.json"
```

---

## Security Note

The dashboard container mounts the Docker socket:

```yaml
volumes:
  - /var/run/docker.sock:/var/run/docker.sock:ro
```

This is required so the dashboard can read container stats and logs.

Do not expose the dashboard publicly without protection.

For local-only access, bind it to `127.0.0.1`:

```yaml
ports:
  - "127.0.0.1:8080:8080"
```

Then access it locally or through an SSH tunnel.

---

## Troubleshooting

### Dashboard shows servers but no completed tests

Make sure the `iperf3` containers are running with JSON output enabled:

```yaml
command: ["-s", "--json", "--forceflush"]
```

Then recreate the containers:

```bash
docker compose up -d --force-recreate
```

Run a new test after recreating the containers.

---

### Live speeds work but last test does not update

Check dashboard logs:

```bash
docker logs iperf-dashboard
```

Check an iperf server log:

```bash
docker logs iperf3-server-1
```

You should see JSON output after a test completes.

---

### Port already in use

If port `8080` is already used, change the dashboard port:

```yaml
ports:
  - "8090:8080"
```

Then open:

```text
http://YOUR_SERVER_IP:8090
```

---

## License

MIT License
```
