"""Integration tests for POST /simulate and GET /simulate/stream.

The server must already be running on http://127.0.0.1:8000:

    cd Backend
    uvicorn server:app --host 0.0.0.0

The module uses only the standard library (http.client, json, threading), so
no extra dependency is required.

Run from Backend/:

    python tests/test_sse_client.py
    python -m pytest tests/test_sse_client.py -v
"""

import http.client
import json
import threading
import time

HOST = "127.0.0.1"
PORT = 8000
TIMEOUT_S = 10


def _post_simulate(num_pulses=300, num_runs=2, experiment="grangier_hwp"):
    """Posts to /simulate and returns (status_code, parsed_json_body)."""
    conn = http.client.HTTPConnection(HOST, PORT, timeout=TIMEOUT_S)
    body = json.dumps({
        "experiment": experiment,
        "parameters": {"num_pulses": num_pulses, "num_runs": num_runs},
    })
    try:
        conn.request("POST", "/simulate", body=body,
                     headers={"Content-Type": "application/json"})
        resp = conn.getresponse()
        data = json.loads(resp.read().decode("utf-8"))
        return resp.status, data
    finally:
        conn.close()


def _read_sse_events(resp, max_events=5000):
    """Reads ``data:`` frames from an open SSE response.

    Stops at an event of type ``end``, after ``max_events`` events, or when the
    connection closes. Comment frames and blank separator lines are skipped.
    """
    events = []
    while len(events) < max_events:
        line = resp.readline()
        if not line:
            break
        line = line.decode("utf-8").strip()
        if not line or line.startswith(":"):
            continue
        if line.startswith("data:"):
            payload = json.loads(line[len("data:"):].strip())
            events.append(payload)
            if payload.get("type") == "end":
                break
    return events


def test_post_simulate_returns_ok():
    """A valid request returns 200, status ok, and a non-empty hwp_sweep."""
    status_code, data = _post_simulate()
    assert status_code == 200, f"expected 200, got {status_code}: {data}"
    assert data.get("status") == "ok", f"unexpected response: {data}"
    sweep = data.get("results", {}).get("hwp_sweep", [])
    assert len(sweep) >= 1, f"empty hwp_sweep: {data}"


def test_post_simulate_rejects_unknown_experiment():
    """An unknown experiment returns 400 rather than a 500 or an ok envelope."""
    status_code, data = _post_simulate(experiment="unknown_experiment")
    assert status_code == 400, f"expected 400, got {status_code}: {data}"


def test_stream_yields_progress_events_in_order():
    """The stream delivers start, then progress events, then an ok end event."""
    conn = http.client.HTTPConnection(HOST, PORT, timeout=TIMEOUT_S)
    conn.request("GET", "/simulate/stream")
    resp = conn.getresponse()

    result = {}

    def consume_stream():
        result["events"] = _read_sse_events(resp)

    stream_thread = threading.Thread(target=consume_stream)
    stream_thread.start()

    # The server keeps its progress queue from startup, so connection order
    # does not matter; the pause only avoids racing on slow machines.
    time.sleep(0.2)

    try:
        status_code, post_data = _post_simulate(num_pulses=300, num_runs=2)
        assert status_code == 200
        assert post_data.get("status") == "ok"

        stream_thread.join(timeout=TIMEOUT_S)
    finally:
        conn.close()

    events = result.get("events", [])
    assert len(events) >= 2, f"expected at least start and end, got: {events}"
    assert events[0]["type"] == "start", f"unexpected first event: {events[0]}"
    assert events[-1]["type"] == "end", f"unexpected last event: {events[-1]}"
    assert events[-1]["status"] == "ok", f"run did not end ok: {events[-1]}"

    progress_events = [e for e in events if e["type"] == "progress"]
    assert len(progress_events) > 0, "no progress event was received"

    expected_keys = {
        "type", "experiment", "angle_deg", "detector_mode", "num_test",
        "witness_count", "transmitted_count", "reflected_count",
        "triple_coincidence_count", "g2", "insufficient_statistics",
    }
    missing = expected_keys - set(progress_events[0].keys())
    assert not missing, f"progress event is missing keys: {missing}"


_ALL_TESTS = [
    test_post_simulate_returns_ok,
    test_post_simulate_rejects_unknown_experiment,
    test_stream_yields_progress_events_in_order,
]


if __name__ == "__main__":
    failures = 0
    for test_fn in _ALL_TESTS:
        name = test_fn.__name__
        try:
            test_fn()
            print(f"PASS   {name}")
        except AssertionError as e:
            failures += 1
            print(f"FAIL   {name}: {e}")
        except OSError as e:
            failures += 1
            print(f"ERROR  {name}: cannot reach http://{HOST}:{PORT}; "
                  f"is the server running? ({e})")

    total = len(_ALL_TESTS)
    if failures:
        print(f"\n{failures}/{total} tests failed.")
        raise SystemExit(1)
    print(f"\n{total}/{total} tests passed.")
