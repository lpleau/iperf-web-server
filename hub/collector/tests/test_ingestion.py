import db
import ingestion

SERVER = "iperf3-server-1"
CLIENT_RESULT = {
    "agent": "living-room",
    "server": SERVER,
    "protocol": "tcp",
    "duration_seconds": 10,
    "client_mbps": 943.2,
    "timestamp": "2026-12-23T19:40:10Z",
}


def test_server_side_result_is_ingested_from_fixture_log(tmp_path, fixture_log):
    database = tmp_path / "tests.db"
    db.init_db(database)
    ingestion.ingest_iperf_json(SERVER, fixture_log, database)
    rows = db.list_tests(database)
    assert len(rows) == 1
    entry = rows[0]
    assert entry["server"] == SERVER
    assert entry["protocol"] == "tcp"
    assert entry["duration_seconds"] == 10
    assert entry["timestamp"] == "2026-12-23T19:40:12Z"
    assert entry["server_mbps"] == 943.0
    assert entry["client_mbps"] is None
    assert entry["agent"] is None
    assert entry["status"] == "completed"


def test_ingested_server_result_fills_the_matching_client_test(tmp_path, fixture_log):
    database = tmp_path / "tests.db"
    db.init_db(database)
    db.insert_test(database, CLIENT_RESULT)
    ingestion.ingest_iperf_json(SERVER, fixture_log, database)
    rows = db.list_tests(database)
    assert len(rows) == 1
    assert rows[0]["client_mbps"] == 943.2
    assert rows[0]["server_mbps"] == 943.0


def test_ingestion_correlates_with_a_naive_client_timestamp(tmp_path, fixture_log):
    database = tmp_path / "tests.db"
    db.init_db(database)
    naive = dict(CLIENT_RESULT, timestamp="2026-12-23T19:40:10")
    db.insert_test(database, naive)
    ingestion.ingest_iperf_json(SERVER, fixture_log, database)
    rows = db.list_tests(database)
    assert len(rows) == 1
    assert rows[0]["server_mbps"] == 943.0


def test_ingestion_does_not_fill_a_test_of_a_different_duration(tmp_path, fixture_log):
    database = tmp_path / "tests.db"
    db.init_db(database)
    mismatched = dict(CLIENT_RESULT, duration_seconds=30)
    db.insert_test(database, mismatched)
    ingestion.ingest_iperf_json(SERVER, fixture_log, database)
    rows = db.list_tests(database)
    assert len(rows) == 2
    assert rows[0]["client_mbps"] is None
    assert rows[0]["server_mbps"] == 943.0
    assert rows[1]["server_mbps"] is None