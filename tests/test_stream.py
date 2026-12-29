"""Exercise the actual loopback transport with deterministic planner behavior."""

import http.client
import json
import threading

import pytest

from incident_agent.review.server import create_server


@pytest.fixture
def desk(tmp_path):
    with create_server(tmp_path, 0) as server:
        thread = threading.Thread(target=server.serve_forever, daemon=True)
        thread.start()
        try:
            yield server
        finally:
            server.shutdown()
            thread.join()


def request(desk, path, payload=None, token=None):
    client = http.client.HTTPConnection(*desk.server_address, timeout=10)
    client.request(
        "POST",
        path,
        json.dumps(payload or {}),
        {
            "Content-Type": "application/json",
            "X-Review": token or desk.token,
            "Origin": desk.origin,
        },
    )
    return client.getresponse()


def events(desk, path, payload=None):
    with request(desk, path, payload) as response:
        assert response.status == 200
        assert response.getheader("Content-Type") == "application/x-ndjson"
        return [json.loads(line) for line in response]


def test_stream_precedes_planner_and_handles_failure(desk, monkeypatch):
    from incident_agent.core import llm

    class RestrictedProject(Exception):
        code = 403
        message = (
            "The Gemini API free tier is not available for this project. private-provider-error"
        )

    release = threading.Event()
    closed = []

    class Planner:
        def __init__(self, settings):
            pass

        def choose(self, available, context, usage):
            usage.model_calls += 1
            release.wait(8)
            raise RestrictedProject("private-provider-error")

        def close(self):
            closed.append(True)

    monkeypatch.setenv("GEMINI_API_KEY", "test-only")
    monkeypatch.setattr(llm, "Gemini", Planner)
    with request(desk, "/stream/02/gemini") as response:
        try:
            first = [json.loads(response.readline()) for _ in range(5)]
            assert [e["stage"] for e in first] == ["Triage", "Read", "Warning", "Evidence", "Plan"]
            assert not closed
        finally:
            release.set()
        rest = [json.loads(line) for line in response]
    assert closed == [True]
    assert any(
        e.get("stage") == "Fallback" and "free tier unavailable" in e["detail"] for e in rest
    )
    assert "Gemini free tier unavailable for this project" in rest[-1]["result"]["report"]["trace"]
    assert "private-provider-error" not in json.dumps(rest)
    assert rest[-1]["result"]["report"]["usage"]["model_calls"] == 1
    assert events(desk, "/stream/02/gemini")[0]["stage"] == "Resume"
    assert events(desk, "/stream/02/local")[0]["stage"] == "Triage"


def test_decision_stream(desk):
    path = "/stream/02/local"
    assert request(desk, path, token="wrong").status == 403
    assert request(desk, "/stream/02/invalid").status == 404
    start = events(desk, path)
    assert start[-1]["result"]["status"] == "pending"
    revised = events(desk, path, {"action": "revise", "version": 1, "comment": "Check impact"})
    assert revised[-1]["result"]["version"] == 2
    assert any(e.get("stage") == "Verify" for e in revised)
    assert "error" in events(desk, path, {"action": "approve", "version": 1})[-1]
    assert (
        events(desk, path, {"action": "approve", "version": 2})[-1]["result"]["status"]
        == "approved"
    )
    assert events(desk, "/stream/07/local")[-1]["result"]["status"] == "withheld"


def test_no_key(desk, monkeypatch):
    from incident_agent.review import server

    monkeypatch.setattr(server, "Settings", lambda: type("Missing", (), {"GEMINI_API_KEY": None}))
    assert "GEMINI_API_KEY" in events(desk, "/stream/demo/gemini")[-1]["error"]


def test_planned_review_replay_and_local_isolation(desk, monkeypatch):
    from incident_agent.core import llm

    class Planner:
        def __init__(self, settings):
            pass

        def choose(self, available, context, usage):
            usage.model_calls += 1
            usage.tokens += 10
            return available[:2]

        def close(self):
            pass

    monkeypatch.setenv("GEMINI_API_KEY", "test-only")
    monkeypatch.setattr(llm, "Gemini", Planner)
    path = "/stream/02/gemini"
    local = events(desk, "/stream/02/local")[-1]["result"]
    planned = events(desk, path)[-1]["result"]
    assert planned["report"]["usage"]["tokens"] > 0
    revised = events(desk, path, {"action": "revise", "version": 1, "comment": "Impact?"})
    assert revised[-1]["result"]["report"]["backend"] == "gemini"
    assert revised[-1]["result"]["report"]["usage"]["tokens"] > 0
    assert (
        events(desk, path, {"action": "approve", "version": 2})[-1]["result"]["status"]
        == "approved"
    )
    assert events(desk, "/stream/02/local")[-1]["result"] == local
    client = http.client.HTTPConnection(*desk.server_address, timeout=5)
    try:
        client.request("GET", "/replay/02/2/gemini")
        assert client.getresponse().status == 200
        client.request("GET", "/replay/02/2")
        assert client.getresponse().status == 404
    finally:
        client.close()


def test_upload_preview_and_permissions(desk, tmp_path):
    from pathlib import Path

    data = {"format": "csv", "text": Path("examples/sorter.csv").read_text("utf-8-sig")}
    assert request(desk, "/upload", data, token="bad").status == 403
    preview = json.load(request(desk, "/upload", data))
    assert not (tmp_path / "uploads").exists()
    case = next(iter(preview["cases"]))
    assert request(desk, f"/stream/{case}/local").status == 404
    assert json.load(request(desk, "/upload", {**data, "save": True})) == preview
    assert request(desk, f"/stream/{case}/gemini").status == 403
    package = events(desk, f"/stream/{case}/local")[-1]["result"]
    assert package["report"]["backend"] == "mock"
    assert package["report"]["usage"]["model_calls"] == 0
    assert package["report"]["incident"]["domain"] == "data quality"
