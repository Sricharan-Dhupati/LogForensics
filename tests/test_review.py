from pathlib import Path

import pytest
from typer.testing import CliRunner

from incident_agent.app.cli import app


@pytest.mark.parametrize("case", ["demo", *[f"{x:02}" for x in range(1, 15)]])
def test_review(case, tmp_path):
    from incident_agent.review.workflow import review

    package = review(case, tmp_path)
    location = tmp_path / case / "v1"
    assert (location / "approval.json").exists()
    assert "No changes" in (location / "approval.md").read_text()
    if case in ("05", "06", "07", "12"):
        assert package.status == "withheld" and not package.options and package.next_checks
        return
    assert package.status == "pending" and len(package.options) >= 2
    for option in package.options:
        assert (
            option.risk
            and option.impact
            and option.rollback
            and option.validation
            and option.rationale
        )
        assert set(option.refs) <= {e.id for e in package.report.timeline}
    if case == "demo":
        assert package.options[0].verification == "predicted"


@pytest.mark.parametrize(
    "text",
    [
        "DROP TABLE x",
        "delete from records",
        "Truncate table",
        "purge records",
        "rm -rf /",
        "disable authentication",
        "wipe data",
    ],
)
def test_unsafe(text):
    from incident_agent.review.proposals import destructive

    assert destructive(text)


@pytest.mark.parametrize("action", ["approve", "reject"])
def test_terminal(action, tmp_path):
    from incident_agent.review.workflow import Decision, review

    review("02", tmp_path)
    result = review(
        "02", tmp_path, Decision(action=action, version=1, comment="reviewed", option=1)
    )
    assert result.status == {"approve": "approved", "reject": "rejected"}[action]
    assert review("02", tmp_path) == result
    with pytest.raises(ValueError):
        review("02", tmp_path, Decision(action="approve", version=1))


def test_revision(tmp_path):
    from incident_agent.review.workflow import Decision, review

    before = review("02", tmp_path)
    result = review(
        "02",
        tmp_path,
        Decision(
            action="revise",
            version=1,
            comment="Check downstream impact and rollback. token=private123",
        ),
    )
    assert result.version == 2 and result.status == "pending"
    assert result.report.usage.calls > 0 and result.response and result.history
    assert "private123" not in result.model_dump_json()
    with pytest.raises(ValueError):
        review("02", tmp_path, Decision(action="approve", version=before.version))
    final = review("02", tmp_path, Decision(action="approve", version=2, option=2))
    assert final.history[-1].option == 2 and final.status == "approved"
    assert (tmp_path / "02" / "v1" / "approval.json").is_file()


@pytest.mark.parametrize(
    "action,version,option,comment",
    [("revise", 1, 1, " "), ("approve", 99, 1, ""), ("approve", 1, 50, ""), ("execute", 1, 1, "")],
)
def test_invalid(action, version, option, comment, tmp_path):
    from incident_agent.review.workflow import Decision, review

    review("01", tmp_path)
    with pytest.raises(ValueError):
        review(
            "01", tmp_path, Decision(action=action, version=version, option=option, comment=comment)
        )
    assert review("01", tmp_path).status == "pending"


def test_no_approval_for_weak(tmp_path):
    from incident_agent.review.workflow import Decision, review

    review("07", tmp_path)
    with pytest.raises(ValueError):
        review("07", tmp_path, Decision(action="approve", version=1))


def test_cli(tmp_path):
    runner = CliRunner()
    result = runner.invoke(app, ["review", "09", "--root", str(tmp_path)])
    assert result.exit_code == 0 and "pending" in result.output
    result = runner.invoke(
        app, ["decide", "09", "reject", "--version", "1", "--root", str(tmp_path)]
    )
    assert result.exit_code == 0 and "rejected" in result.output


def test_no_mutation(tmp_path):
    from incident_agent.review.workflow import Decision, review

    path = Path("scenarios/03.json")
    data = path.read_bytes()
    review("03", tmp_path)
    review("03", tmp_path, Decision(action="approve", version=1))
    assert path.read_bytes() == data


def test_review_http(tmp_path):
    import http.client
    import json
    import threading

    from incident_agent.review.server import create_server

    with create_server(tmp_path, 0) as server:
        thread = threading.Thread(target=server.serve_forever, daemon=True)
        thread.start()
        try:
            client = http.client.HTTPConnection(*server.server_address)
            client.request("GET", "/api/02")
            assert json.load(client.getresponse())["status"] == "pending"
            payload = json.dumps({"version": 1, "action": "approve"})
            client.request("POST", "/api/02", payload)
            assert client.getresponse().status == 403
            for expected in [200, 409]:
                client.request(
                    "POST",
                    "/api/02",
                    payload,
                    {
                        "X-Review": server.token,
                        "Origin": server.origin,
                        "Content-Type": "application/json",
                    },
                )
                response = client.getresponse()
                response.read()
                assert response.status == expected
        finally:
            server.shutdown()


def test_investigate_to_review(tmp_path):
    runner = CliRunner()
    result = runner.invoke(
        app,
        ["investigate", "02", "--output", str(tmp_path), "--review-root", str(tmp_path / "queue")],
    )
    assert result.exit_code == 0
    import json

    package = json.loads((tmp_path / "queue/02/v1/approval.json").read_text())
    assert package["report"] == json.loads((tmp_path / "report.json").read_text())


def test_replay_and_revision_option(tmp_path):
    from incident_agent.review.workflow import Decision, review

    report = review("02", tmp_path)
    assert (tmp_path / "02/v1/replay.html").is_file()
    revised = review(
        "02",
        tmp_path,
        Decision(action="revise", version=1, option=2, comment="please check rollback"),
    )
    assert report.options[1].rollback in revised.response


def test_duplicate_initial(tmp_path):
    from incident_agent.review.workflow import review

    p = review("02", tmp_path)
    with pytest.raises(ValueError):
        review("02", tmp_path, initial=p.report)


def test_queue_does_not_start_other_incidents(tmp_path):
    from incident_agent.review.workflow import Decision, review, saved_reviews

    cases = ["02", "07", "10"]
    assert saved_reviews(tmp_path, cases) == {}
    assert not (tmp_path / "gate.sqlite").exists()
    review("02", tmp_path)
    review("07", tmp_path)
    review("02", tmp_path, Decision(action="revise", version=1, comment="Check impact"))
    assert saved_reviews(tmp_path, cases) == {
        "02": {"status": "pending", "version": 2},
        "07": {"status": "withheld", "version": 1},
    }
    review("02", tmp_path, Decision(action="reject", version=2))
    assert saved_reviews(tmp_path, cases)["02"]["status"] == "rejected"
    assert not (tmp_path / "10").exists()


def test_level2_package(tmp_path):
    import json

    from incident_agent.review.workflow import Decision, review

    package = review("02", tmp_path)
    assert "memory_mb" in package.options[0].target
    assert (
        "512" in package.options[0].proposed_change and "1024" in package.options[0].proposed_change
    )
    assert any("suspicious instruction" in item for item in package.report.trace)
    review("02", tmp_path, Decision(action="approve", version=1))
    folder = tmp_path / "02/v1"
    saved = json.loads((folder / "approval.json").read_text("utf8"))
    assert saved["executed"] is False and saved["status"] == "approved"
    assert "No changes applied" in (folder / "approval.md").read_text("utf8")
