import json
import sqlite3
from pathlib import Path

import pytest
from typer.testing import CliRunner

from incident_agent.app.cli import app


@pytest.mark.parametrize(
    "case,domain",
    [
        ("01", "permissions"),
        ("02", "configuration"),
        ("03", "data quality"),
        ("04", "rate limiting"),
        ("05", "none"),
        ("06", "unknown"),
        ("07", "unknown"),
        ("08", "capacity"),
    ],
)
def test_case(case, domain, tmp_path):
    result = CliRunner().invoke(app, ["investigate", case, "--output", str(tmp_path)])
    assert result.exit_code == 0, (result.output, result.exception)
    raw = (tmp_path / "report.json").read_text()
    d = json.loads(raw)
    assert d["incident"]["domain"] == domain
    assert bool(d["cause"]) == (domain not in ("none", "unknown"))
    assert "private@example.org" not in raw
    assert all(json.loads(line) for line in (tmp_path / "trace.jsonl").read_text().splitlines())
    with sqlite3.connect(tmp_path / "evidence.sqlite") as db:
        ids = {row[0] for row in db.execute("select id from evidence")}
        assert ids and set(d["citations"]) <= ids
    if domain == "unknown":
        assert d["missing"] and d["confidence"] == "low"
    if case == "03":
        assert d["incident"]["status"] == "confirmed"


def test_traversal():
    assert CliRunner().invoke(app, ["investigate", "../evals/expected"]).exit_code == 2


def test_changed_policy(tmp_path):
    from incident_agent.config import Settings
    from incident_agent.connectors.fixtures import Fixture
    from incident_agent.graph.build import investigate

    data = json.loads(Path("scenarios/02.json").read_text())
    data["records"]["config"]["data"]["limit"] = 999999
    source = Fixture(data)
    d = investigate(source.signal, source, Settings(IA_LLM="mock"))
    assert not d.cause and d.missing


def test_early_stop():
    from incident_agent.config import Settings
    from incident_agent.connectors.fixtures import Fixture
    from incident_agent.graph.build import investigate

    source = Fixture.load("05")
    d = investigate(source.signal, source, Settings(IA_LLM="mock"))
    assert d.usage.calls == 3
    assert not d.affected


def test_hardened_redaction():
    from incident_agent.core.mask import mask

    assert "555" not in mask("tel: +1 (415) 555-0100")
    assert "secret-value" not in mask("https://test.invalid/?access_token=secret-value")


def test_conflicting_controls():
    from incident_agent.config import Settings
    from incident_agent.connectors.fixtures import Fixture
    from incident_agent.graph.build import investigate

    data = json.loads(Path("scenarios/02.json").read_text())
    data["records"]["contract"] = data["records"]["config"]
    d = Fixture(data)
    assert not investigate(d.signal, d, Settings(IA_LLM="mock")).cause


def test_eval_score():
    from evals.run import evaluate

    rows = evaluate()
    assert len(rows) >= 10 and all(r["pass"] for r in rows)


def test_unchecked_control_under_budget():
    from incident_agent.config import Settings
    from incident_agent.connectors.fixtures import Fixture
    from incident_agent.graph.build import investigate

    data = json.loads(Path("scenarios/02.json").read_text())
    data["records"]["contract"] = data["records"]["config"]
    source = Fixture(data)
    d = investigate(source.signal, source, Settings(IA_LLM="mock", IA_MAX_TOOL_CALLS=3))
    assert not d.cause and d.missing


def test_query_regression():
    from incident_agent.config import Settings
    from incident_agent.connectors.fixtures import Fixture
    from incident_agent.graph.build import investigate

    source = Fixture.load("09")
    d = investigate(source.signal, source, Settings(IA_LLM="mock"))
    assert d.incident.domain == "SQL transformation"
    assert "depot_code" in d.cause


def test_unknown_metric():
    from incident_agent.config import Settings
    from incident_agent.connectors.fixtures import Fixture
    from incident_agent.graph.build import investigate

    source = Fixture(
        json.loads(
            Path("scenarios/08.json").read_text().replace("queue_depth", "container_wait_seconds")
        )
    )
    d = investigate(source.signal, source, Settings(IA_LLM="mock"))
    assert "container_wait_seconds" in d.cause


def test_unrelated_history_is_not_proof():
    from incident_agent.config import Settings
    from incident_agent.connectors.fixtures import Fixture
    from incident_agent.graph.build import investigate

    data = json.loads(Path("scenarios/09.json").read_text())
    data["records"]["history"]["data"]["sql"] = "SELECT id FROM invoices"
    source = Fixture(data)
    assert not investigate(source.signal, source, Settings(IA_LLM="mock")).cause


def test_dynamic_planner_is_bounded():
    from incident_agent.config import Settings
    from incident_agent.connectors.fixtures import Fixture
    from incident_agent.graph.build import investigate

    class Planner:
        idea = "Is a lower memory cap responsible?"

        def choose(self, available, context, usage):
            assert "log" not in str(context)
            return ["config", "metrics"] if "config" in available else ["history", "dependencies"]

    source = Fixture.load("02")
    d = investigate(source.signal, source, Settings(IA_LLM="gemini"), Planner())
    assert d.hypotheses[-1].assessment == "open"
    assert d.checks["would_pass_old_limit"]
    assert "deployment" not in [e.source for e in d.timeline]
