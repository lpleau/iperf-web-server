import json
import threading
import time
from json import JSONDecodeError

# A buffer larger than this holds no hope of decoding (corrupt stream);
# drop it rather than grow it forever.
MAX_BUFFER_BYTES = 5_000_000


def extract_json_results(buffer):
    """Pull complete JSON objects out of log text.

    Returns (objects, remaining_buffer): the objects in arrival order, plus
    whatever trailing text could not be decoded yet (a partial object, or
    log noise between objects).
    """
    decoder = json.JSONDecoder()
    results = []
    while True:
        start_idx = buffer.find("{")
        if start_idx == -1:
            buffer = "" if len(buffer) > MAX_BUFFER_BYTES else buffer
            break
        buffer = buffer[start_idx:]
        try:
            obj, end_idx = decoder.raw_decode(buffer)
        except JSONDecodeError:
            buffer = "" if len(buffer) > MAX_BUFFER_BYTES else buffer
            break
        results.append(obj)
        buffer = buffer[end_idx:]
    return results, buffer


def watch_container_logs(container_names, ingest):
    """Follow iPerf3 server container logs and hand each JSON result to ingest.

    Mirrors the legacy dashboard's log-watching loop, but delegates every
    parsed result to the collector's ingestion path. The docker import is
    lazy so the module can be imported (and the collector tested) without
    Docker present. One thread follows each container, as in the legacy code.
    """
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
    while True:
        try:
            buffer = ""
            container = client.containers.get(container_name)
            # tail=1000 lets the collector pick up recent completed Tests
            # after a restart.
            for chunk in container.logs(stream=True, follow=True, tail=1000):
                buffer += chunk.decode("utf-8", errors="ignore")
                results, buffer = extract_json_results(buffer)
                for obj in results:
                    ingest(container_name, obj)
        except Exception as error:
            print(f"log watch error for {container_name}: {error}")
            time.sleep(5)