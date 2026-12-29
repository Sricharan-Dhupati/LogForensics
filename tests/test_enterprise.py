import json
from datetime import datetime, timedelta, timezone
from threading import Thread

import httpx
import pytest

from incident_agent.connectors.enterprise import Target, collect, targets
from incident_agent.connectors.uploads import ingest
from incident_agent.core.models import Signal
from incident_agent.review.enterprise import assess, investigate_upload
from incident_agent.review.server import create_server

SHA = "a" * 40
NOW = datetime.now(timezone.utc)
TARGET = Target(
    kubernetes="https://cluster.example",
    prometheus="https://metric.example",
    namespace="prod",
    deployment="checkout",
    repository="team/shop",
)
SIGNAL = Signal(service="checkout", observed_at=NOW, run_id="sample")


def provider(req, mode):
    assert req.method == "GET"
    path = req.url.path
    if path == "/apis/apps/v1/namespaces/prod/deployments/checkout":
        conditions = [dict(type="Progressing", status="False", reason="ProgressDeadlineExceeded")]
        return dict(
            metadata=dict(name="checkout", namespace="prod", generation=3),
            spec=dict(
                replicas=4,
                template=dict(
                    metadata=dict(annotations={"org.opencontainers.image.revision": SHA})
                ),
            ),
            status=dict(
                observedGeneration=2 if mode == "behind" else 3,
                availableReplicas=4 if mode == "healthy" else 2,
                conditions=[] if mode == "capacity" else conditions,
            ),
        )
    if path == "/api/v1/query":
        query = req.url.params["query"]
        assert 'service:http_5xx_ratio:rate5m{namespace="prod",deployment="checkout"}' in query
        ts = float(req.url.params["time"])
        value = "0.01" if mode == "quiet" else "0.12"
        if query.startswith("timestamp("):
            value = str(ts - (200 if mode == "stale" else 10))
        row = dict(metric=dict(namespace="prod", deployment="checkout"), value=[ts, value])
        return dict(
            status="success",
            data=dict(resultType="vector", result=[row, row] if mode == "ambiguous" else [row]),
        )
    assert path == "/repos/team/shop/git/commits/" + SHA
    return dict(
        sha="b" * 40 if mode == "wrong" else SHA, committer=dict(date="2020-01-01T00:00:00Z")
    )


@pytest.mark.parametrize(
    "mode",
    [
        "stalled",
        "capacity",
        "behind",
        "healthy",
        "quiet",
        "stale",
        "ambiguous",
        "wrong",
        "denied",
        "redirect",
        "timeout",
    ],
)
def test_evidence_policy(mode, monkeypatch):
    for key, value in [("KUBE", "k"), ("PROM", "p"), ("GITHUB", "g")]:
        monkeypatch.setenv("IA_" + key + "_TOKEN", "private-" + value)

    def handler(req):
        assert (
            req.headers["authorization"]
            == "Bearer private-"
            + {"cluster.example": "k", "metric.example": "p", "api.github.com": "g"}[req.url.host]
        )
        if mode == "redirect":
            return httpx.Response(302, headers={"Location": "https://invalid.example"})
        if mode == "denied":
            return httpx.Response(403, text="private-message")
        if mode == "timeout":
            raise httpx.ReadTimeout("private-message")
        return httpx.Response(200, json=provider(req, mode))

    with httpx.Client(transport=httpx.MockTransport(handler)) as client:
        evidence = collect(client, TARGET, NOW)
    advice = assess(SIGNAL, TARGET, NOW, evidence)
    assert "private-" not in str(advice)
    assert not advice["executed"]
    if mode in ("stalled", "capacity"):
        assert advice["status"] == "advisory"
        assert ("rollback" if mode == "stalled" else "2 of 4") in advice["action"]
        assert advice["validation"] and advice["rollback"] and advice["approval"]
    else:
        assert advice["status"] == "withheld" and "action" not in advice


@pytest.mark.parametrize(
    "patch",
    [
        {"github": "http://example.org"},
        {"kubernetes": "https://user:pass@foo.example"},
        {"deployment": "../test"},
        {"metric": "sum(x)"},
        {"repository": "../other"},
    ],
)
def test_invalid_mapping(patch):
    with pytest.raises(ValueError):
        Target.model_validate({**TARGET.model_dump(), **patch})


def upload(root, when):
    text = when.strftime("%y/%m/%d %H:%M:%S ERROR checkout: timeout")
    return next(iter(ingest(json.dumps(dict(format="log", text=text, save=True)), root)["cases"]))


def test_no_network_for_stale_or_unmapped(tmp_path):
    for when, mapping in [
        (NOW, {}),
        (NOW - timedelta(days=1), {"checkout": TARGET}),
        (NOW + timedelta(days=1), {"checkout": TARGET}),
    ]:
        advice = investigate_upload(tmp_path, upload(tmp_path, when), mapping)
        assert advice["status"] == "withheld" and advice["evidence"] == {}


def test_desk_protected(tmp_path, monkeypatch):
    key = upload(tmp_path, NOW)
    monkeypatch.setattr("incident_agent.review.server.targets", lambda: {})
    with create_server(tmp_path, 0) as server:
        thread = Thread(target=server.serve_forever, daemon=True)
        thread.start()
        try:
            with httpx.Client(base_url=server.origin, trust_env=False) as client:
                path = "/enterprise/" + key
                assert client.post(path, json={}).status_code == 403
                client.headers.update({"Origin": server.origin, "X-Review": server.token})
                assert client.post(path, json={"url": "https://example.org"}).status_code == 400
                assert client.post(path, json={}).json()["status"] == "withheld"
                assert client.get(path).status_code == 404
        finally:
            server.shutdown()
            thread.join()


def test_credentials_are_limited_to_one_endpoint_per_provider(tmp_path, monkeypatch):
    path = tmp_path / "mapping.json"
    config = TARGET.model_dump(mode="json")
    path.write_text(
        json.dumps({"a": config, "b": {**config, "kubernetes": "https://another.example"}})
    )
    monkeypatch.setenv("IA_KUBE_TOKEN", "test")
    with pytest.raises(ValueError):
        targets(path)


def test_revision_after_incident():
    with httpx.Client(
        transport=httpx.MockTransport(
            lambda req: httpx.Response(200, json=provider(req, "stalled"))
        )
    ) as client:
        evidence = collect(client, TARGET, NOW)
    evidence["github"]["committed_at"] = (NOW + timedelta(days=1)).isoformat()
    assert assess(SIGNAL, TARGET, NOW, evidence)["status"] == "withheld"
