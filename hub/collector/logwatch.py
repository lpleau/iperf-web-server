import json
import time
from json import JSONDecodeError


def watch_container_logs(container_names, ingest):
    """Follow iPerf3 server container logs and hand each JSON result to ingest.

    Mirrors the legacy dashboard's log-watching loop, but delegates every
    parsed result to the collector's ingestion path. The docker import is
    lazy so the module can be imported (and the collector tested) without
    Docker present. One thread follows each container, as in the legacy code.
    """
    import threading

    import docker

    client = docker.from_env()
    for container_name in container_names:
        thread = threading.Thread(
            target=_watch_one,
            args=(client, container_name, ingest),
            daemon=True,
        )
        thread.start()


def _watch_one(client, container_name, ingest):
    decoder = json.JSONDecoder()
    while True:
        try:
            container = client.containers.get(container_name)
            buffer = ""
            # tail=1000 lets the collector pick up recent completed Tests
            # after a restart.
            for chunk in container.logs(stream=True, follow=True, tail=1000):
                text = chunk.decode("utf-8", errors="ignore")
                buffer += text
                while True:
                    start_idx = buffer.find("{")
                    if start_idx == -1:
                        if len(buffer) > 10000:
                            buffer = ""
                        break
                    if start_idx > 0:
                        buffer = buffer[start_idx:]
                    try:
                        obj, end_idx = decoder.raw_decode(buffer)
                    except JSONDecodeError:
                        if len(buffer) > 5_000_000:
                            buffer = ""
                        break
                    ingest(container_name, obj)
                    buffer = buffer[end_idx:]
        except Exception as error:
            print(f"log watch error for {container_name}: {error}")
            time.sleep(5)