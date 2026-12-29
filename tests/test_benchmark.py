"""Synthetic benchmark checks and bounded provider failure drills."""

import json
from types import SimpleNamespace
from unittest.mock import Mock

import pytest

from evals.benchmark import run, summary
from incident_agent.config import Settings
from incident_agent.connectors.fixtures import Fixture
from incident_agent.connectors.uploads import Invalid, ingest
from incident_agent.core.llm import Gemini
from incident_agent.core.models import UsageMetrics
from incident_agent.graph.build import PlannerUnavailable, investigate
from incident_agent.review.workflow import Decision, review


def test_matched_suite():
    report = run()
    baseline, offline = report["groups"].values()
    assert len({r["case"] for r in offline}) == 60
    assert [r["case"] for r in baseline] == [r["case"] for r in offline]
    assert summary(baseline)["recall"] == 90
    assert summary(offline)["diagnosable"] == 15
    assert all(r["pass"] for r in offline)
    assert summary(offline)["unsupported"] == 0
    assert summary(offline)["valid_refs"] == 100
    assert summary(offline)["cause_accuracy"] == 100


@pytest.mark.parametrize("code,count", [(403, 1), (429, 1), (503, 3), (504, 3)])
def test_retries(monkeypatch, code, count):
    client = Mock()
    monkeypatch.setattr("google.genai.Client", Mock(return_value=client))
    sleep = Mock()
    monkeypatch.setattr("incident_agent.core.llm.time.sleep", sleep)
    err = RuntimeError("private")
    err.code = code
    client.models.generate_content.side_effect = err
    g = Gemini(Settings(GEMINI_API_KEY="fake", IA_RETRIES=2))
    usage = UsageMetrics()
    with pytest.raises(RuntimeError):
        g.choose(["run"], {}, usage)
    assert client.models.generate_content.call_count == count
    assert usage.retries == count - 1
    assert [c.args[0] for c in sleep.call_args_list] == [0.5, 1][: count - 1]


def test_timeout_recovers(monkeypatch):
    client = Mock()
    monkeypatch.setattr("google.genai.Client", Mock(return_value=client))
    monkeypatch.setattr("incident_agent.core.llm.time.sleep", Mock())
    client.models.generate_content.side_effect = [
        TimeoutError(),
        SimpleNamespace(
            text='{"tools":["run"]}', usage_metadata=SimpleNamespace(total_token_count=9)
        ),
    ]
    usage = UsageMetrics()
    assert Gemini(Settings(GEMINI_API_KEY="fake", IA_RETRIES=1)).choose(["run"], {}, usage) == [
        "run"
    ]
    assert (usage.tokens, usage.retries, usage.model_calls) == (9, 1, 1)


@pytest.mark.parametrize("case", ["02", "09", "10"])
@pytest.mark.parametrize("failure", [True, False])
def test_strict_failure(case, failure):
    source = Fixture.load(case)
    planner = Mock(idea=None)
    planner.choose.return_value = []
    if failure:
        planner.choose.side_effect = TimeoutError("private")
    with pytest.raises(PlannerUnavailable) as e:
        investigate(source.signal, source, Settings(IA_LLM="gemini", IA_STRICT=True), planner)
    assert "private" not in str(e.value)
    assert planner.choose.call_count == 1


def test_estimate():
    def choose(available, context, usage):
        usage.model_calls += 1
        usage.tokens += 100
        return available[:2]

    source = Fixture.load("10")
    report = investigate(
        source.signal,
        source,
        Settings(IA_LLM="gemini", IA_STRICT=True, IA_USD_PER_MILLION=2),
        SimpleNamespace(choose=choose),
    )
    assert report.usage.estimated_usd == report.usage.tokens * 2 / 1_000_000
    assert report.usage.latency_ms > 0


def test_upload_limits(tmp_path):
    rows = []
    for i in range(100):
        for j in range(20):
            rows.append(
                dict(
                    service="etl",
                    run_id=str(i),
                    ts="2026-12-01T09:00:00Z",
                    **(
                        {"state": "failed"}
                        if not j
                        else {"type": "edge", "upstream": "etl", "downstream": f"s{j}"}
                    ),
                )
            )

    def load():
        return ingest(json.dumps(dict(format="json", text=json.dumps(rows))), tmp_path)

    assert len(load()["cases"]) == 100
    rows.append(rows[0])
    with pytest.raises(Invalid):
        load()
    with pytest.raises(Invalid):
        ingest(json.dumps(dict(format="log", text="a" * 1048577)), tmp_path)


def test_resume_after_export_failure(tmp_path, monkeypatch):
    review("02", tmp_path)
    with monkeypatch.context() as m:
        m.setattr("incident_agent.review.workflow.write_package", Mock(side_effect=OSError))
        with pytest.raises(OSError):
            review("02", tmp_path, Decision(version=1, action="approve"))
    restored = review("02", tmp_path)
    assert restored.status == "approved" and len(restored.history) == 1
    assert json.loads((tmp_path / "02/v1/approval.json").read_text("utf8"))["status"] == "approved"
