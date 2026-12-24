import os

import logwatch

FIXTURE = os.path.join(os.path.dirname(__file__), "fixtures", "iperf_result.json")


def _fixture_text():
    with open(FIXTURE, encoding="utf-8") as f:
        return f.read()


def test_decode_layer_extracts_json_results_from_noisy_log_text():
    noisy = "iperf3 server log noise\n" + _fixture_text() + "\n"
    results, rest = logwatch.extract_json_results(noisy)
    assert len(results) == 1
    assert results[0]["end"]["sum_received"]["bits_per_second"] == 943000000
    assert "{" not in rest


def test_decode_layer_handles_multiple_concatenated_results():
    fixture = _fixture_text()
    results, rest = logwatch.extract_json_results(fixture + fixture)
    assert len(results) == 2
    assert "{" not in rest


def test_decode_layer_leaves_a_partial_result_for_the_next_chunk():
    fixture = _fixture_text()
    partial = fixture[: len(fixture) // 2]
    results, rest = logwatch.extract_json_results(partial)
    assert results == []
    assert rest == partial