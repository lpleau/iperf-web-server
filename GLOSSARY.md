# iPerf Network Testing Platform

Distributed network throughput testing: iPerf3 servers hosted on small hub devices, lightweight client agents installed on devices around the network, and a central collector that stores test history and serves a modern, mobile-friendly dashboard.

## Language

**Hub**:
The small device (typically a Raspberry Pi) that hosts the iPerf3 server(s) and the collector; the anchor of the network under test.
_Avoid_: Master, main server, host

**Collector**:
The central service on the hub that receives test reports from client agents, stores test history, and serves the dashboard.
_Avoid_: Backend, server (ambiguous), dashboard service

**Client agent**:
The lightweight daemon installed on a client device that registers with the collector, runs iPerf3 tests, and reports results back.
_Avoid_: iPerf client, client, probe

**Test**:
A single iPerf3 measurement between a client agent and an iPerf3 server, stored as one entry of history.
_Avoid_: Run, session, sample