import json
from pathlib import Path

import pytest

from incident_agent.config import Settings
from incident_agent.connectors.fixtures import Fixture
from incident_agent.graph.build import investigate


def solve(data):
    source = Fixture(data)
    return investigate(source.signal, source, Settings(IA_LLM="mock"))


def load():
    return json.loads(Path("scenarios/10.json").read_text())


def test_event_change():
    d = solve(load())
    assert d.incident.domain == "routing" and d.checks["prior_route_healthy"]
    assert d.affected == ["eta_board", "route_cache"]
    assert len(d.citations) >= 3


@pytest.mark.parametrize("field", ["trace", "status", "target"])
def test_unmatched(field):
    data = load()
    data["events"][1][field] = 200 if field == "status" else "other"
    d = solve(data)
    assert d.incident.domain == "unknown" and not d.cause and d.missing


def test_no_history_claim():
    data = load()
    data["events"] = data["events"][1:]
    d = solve(data)
    assert d.incident.domain == "dependency" and "route change" not in d.cause


def test_temporal_cutoff():
    data = load()
    data["events"][1]["ts"] = "2099-01-01T00:00:00Z"
    assert not solve(data).cause


def test_retrieval():
    from incident_agent.retrieval.history import matches

    assert matches("memory_mb")
    assert not matches("bogusnothing")


def test_bad_history():
    d = solve(json.loads(Path("scenarios/07.json").read_text()))
    assert d.leads and not d.cause


def test_dashboard_safe(tmp_path):
    from incident_agent.reporting.dashboard import export

    data = load()
    data["events"][1]["log"] = "</script><script>alert(1)</script>"
    export({"10": solve(data)}, tmp_path / "ui.html")
    assert "</script><script>alert" not in (tmp_path / "ui.html").read_text()


def test_untrusted_dashboard_blob(tmp_path):
    from incident_agent.reporting.dashboard import export

    data = load()
    data["signal"]["run_id"] = "</script><script>alert(1)</script>"
    export({"10": solve(data)}, tmp_path / "ui.html")
    assert "</script><script>alert" not in (tmp_path / "ui.html").read_text()


def test_same_redaction_is_not_same_identity():
    data = load()
    data["events"][1]["trace"] = "a@example.org"
    data["events"][-1]["trace"] = "b@example.org"
    assert solve(data).cause is None


def test_post_failure_topology():
    data = load()
    data["events"][3]["ts"] = "2026-12-21T10:05:59Z"
    assert solve(data).affected == []


def test_future_signal_fields_masked():
    data = load()
    data["signal"]["run_id"] = "a@example.org"
    assert "example.org" not in solve(data).model_dump_json()
