import json
from pathlib import Path

import pytest

from incident_agent.connectors.uploads import Invalid, ingest, uploads
from incident_agent.review.workflow import Decision, review

CSV = Path("examples/sorter.csv").read_text("utf-8-sig")
HTTP = Path("examples/eta.jsonl").read_text("utf-8-sig")


def load(root, text, fmt="csv", **kwargs):
    return ingest(json.dumps(dict(text=text, format=fmt, save=True, **kwargs)), root)


def test_silent_breach(tmp_path):
    result = load(tmp_path, CSV)
    first, second = result["cases"]
    assert result["late"] == result["skipped"] == 1
    assert set(uploads(tmp_path)) == {first, second}
    package = review(first, tmp_path)
    assert package.report.incident.domain == "data quality"
    assert package.report.affected == ["dispatch", "eta"]
    assert package.status == "pending"
    assert review(second, tmp_path).status == "withheld"
    assert (
        review(
            first, tmp_path, Decision(action="revise", version=1, comment="Check impact")
        ).version
        == 2
    )
    assert review(first, tmp_path, Decision(action="approve", version=2)).status == "approved"
    assert review(first, tmp_path).status == "approved"
    assert list(load(tmp_path, CSV)["cases"]) == [first, second]


@pytest.mark.parametrize(
    "original,changed",
    [("measurement,,valid_pct,89", "measurement,,valid_pct,97"), ("measurement", "history")],
)
def test_no_corroboration(tmp_path, original, changed):
    key = next(iter(load(tmp_path, CSV.replace(original, changed))["cases"]))
    package = review(key, tmp_path)
    assert not package.report.cause and package.status == "withheld"


def test_http(tmp_path):
    (key,) = load(tmp_path, HTTP, "jsonl")["cases"]
    assert review(key, tmp_path).report.checks["matched_request"]
    (other,) = load(tmp_path, HTTP.replace("dispatch", "different", 1), "jsonl")["cases"]
    assert review(other, tmp_path).status == "withheld"


def test_capacity_log(tmp_path):
    text = "\n".join(
        f"time=2026-01-01T00:00:0{i}Z service=hub run_id=q2 metric=ram {line}"
        for i, line in enumerate(
            [
                "type=capacity operator=max limit=256",
                "type=metrics value=360",
                "type=run value=360 state=failed password=omit-me",
            ]
        )
    )
    (key,) = load(tmp_path, text, "log")["cases"]
    assert review(key, tmp_path).report.incident.domain == "capacity"
    assert "omit-me" not in (tmp_path / "uploads" / (key + ".json")).read_text()


def test_manual_mapping(tmp_path):
    row = dict(ts="2025-10-01T01:02:03Z", worker="new", run_id="42", state="failed")
    (key,) = load(tmp_path, json.dumps([row]), "json", mapping={"service": "worker"})["cases"]
    assert review(key, tmp_path).report.signal.service == "new"


@pytest.mark.parametrize(
    "bad",
    [
        "",
        "ts,ts\n1,2",
        CSV.replace("09:04:00Z", "09:04:00"),
        CSV.replace("89", "NaN"),
        CSV + CSV.splitlines()[5],
        CSV.replace("sorter", "customer@example.org"),
    ],
)
def test_invalid_upload(tmp_path, bad):
    with pytest.raises(Invalid):
        load(tmp_path, bad)
    assert not uploads(tmp_path)
