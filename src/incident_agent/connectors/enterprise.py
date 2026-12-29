"""Read only operator-selected resources. Never derive destinations from logs."""

import json
import os
import re
from datetime import datetime
from pathlib import Path
from typing import Annotated

import httpx
from pydantic import Field, HttpUrl, TypeAdapter, field_validator

from incident_agent.core.models import Contract

Name = Annotated[str, Field(pattern=r"^[a-z0-9]([a-z0-9-]{0,61}[a-z0-9])?$")]


class Target(Contract):
    kubernetes: HttpUrl
    prometheus: HttpUrl
    github: HttpUrl = HttpUrl("https://api.github.com")
    namespace: Name
    deployment: Name
    repository: str = Field(pattern=r"^[A-Za-z0-9_-][A-Za-z0-9_.-]*/[A-Za-z0-9_-][A-Za-z0-9_.-]*$")
    metric: str = Field(
        default="service:http_5xx_ratio:rate5m", pattern=r"^[a-zA-Z_:][a-zA-Z0-9_:]*$"
    )
    threshold: float = Field(default=0.05, gt=0, le=1)

    @field_validator("kubernetes", "prometheus", "github")
    @classmethod
    def endpoint(cls, url):
        if (
            url.username
            or url.password
            or url.query
            or url.fragment
            or (url.scheme != "https" and url.host != "127.0.0.1")
        ):
            raise ValueError("Expected HTTPS or loopback endpoint")
        return url


def targets(path=Path("enterprise.json")):
    if not path.exists():
        return {}
    mapping = TypeAdapter(dict[str, Target]).validate_json(path.read_bytes())
    # Credentials are provider-wide for this process. Never fan out a token.
    for provider, token in (
        ("kubernetes", "IA_KUBE_TOKEN"),
        ("prometheus", "IA_PROM_TOKEN"),
        ("github", "IA_GITHUB_TOKEN"),
    ):
        if os.environ.get(token) and len({str(getattr(t, provider)) for t in mapping.values()}) > 1:
            raise ValueError("Use one authenticated endpoint per provider")
    return mapping


def get(client, base, path, token, params=None):
    secret = os.environ.get(token)
    headers = {"Authorization": "Bearer " + secret} if secret else {}
    with client.stream(
        "GET", str(base).rstrip("/") + path, params=params, headers=headers, follow_redirects=False
    ) as response:
        response.raise_for_status()
        data = bytearray()
        for chunk in response.iter_bytes(65536):
            data.extend(chunk)
            if len(data) > 1048576:
                raise ValueError("Oversized response")
        return json.loads(data)


def deployment(client, t):
    obj = get(
        client,
        t.kubernetes,
        f"/apis/apps/v1/namespaces/{t.namespace}/deployments/{t.deployment}",
        "IA_KUBE_TOKEN",
    )
    meta, spec, status = obj["metadata"], obj["spec"], obj["status"]
    if (
        (meta["name"], meta["namespace"]) != (t.deployment, t.namespace)
        or status["observedGeneration"] != meta["generation"]
        or meta.get("deletionTimestamp")
        or spec.get("paused")
    ):
        raise ValueError("Deployment unavailable")
    desired = spec["replicas"]
    available = status["availableReplicas"]
    if type(desired) is not int or type(available) is not int or desired < 1 or available < 0:
        raise ValueError("Invalid replicas")
    stalled = any(
        c.get("type") == "Progressing"
        and c.get("status") == "False"
        and c.get("reason") == "ProgressDeadlineExceeded"
        for c in status.get("conditions", [])
    )
    sha = (
        spec["template"]["metadata"]
        .get("annotations", {})
        .get("org.opencontainers.image.revision", "")
    )
    return dict(
        desired=desired,
        available=available,
        stalled=stalled,
        revision=sha if re.fullmatch("[0-9a-f]{40}", sha) else None,
    )


def ratio(client, t, now):
    query = t.metric + '{namespace="' + t.namespace + '",deployment="' + t.deployment + '"}'
    obj = get(
        client,
        t.prometheus,
        "/api/v1/query",
        "IA_PROM_TOKEN",
        {"query": query, "time": now.timestamp()},
    )
    if obj["status"] != "success" or obj.get("warnings") or obj["data"]["resultType"] != "vector":
        raise ValueError("Incomplete query")
    (row,) = obj["data"]["result"]
    labels = row["metric"]
    if labels["namespace"] != t.namespace or labels["deployment"] != t.deployment:
        raise ValueError("Unexpected series")
    stamp, value = row["value"]
    # Instant queries stamp results with evaluation time. Check actual sample time too.
    stamps = get(
        client,
        t.prometheus,
        "/api/v1/query",
        "IA_PROM_TOKEN",
        {"query": "timestamp(" + query + ")", "time": now.timestamp()},
    )
    if (
        stamps["status"] != "success"
        or stamps.get("warnings")
        or stamps["data"]["resultType"] != "vector"
    ):
        raise ValueError("Missing timestamp")
    (sample,) = stamps["data"]["result"]
    if {k: v for k, v in labels.items() if k != "__name__"} != sample["metric"]:
        raise ValueError("Different series")
    age = now.timestamp() - float(sample["value"][1])
    if (
        not abs(float(sample["value"][0]) - now.timestamp()) <= 1
        or not 0 <= age <= 120
        or not isinstance(value, str)
        or not 0 <= float(value) <= 1
        or not abs(float(stamp) - now.timestamp()) <= 1
    ):
        raise ValueError("Invalid metric")
    return dict(error_ratio=float(value), sample_age_seconds=int(age))


def revision(client, t, sha):
    obj = get(client, t.github, f"/repos/{t.repository}/git/commits/{sha}", "IA_GITHUB_TOKEN")
    if obj["sha"] != sha:
        raise ValueError("Revision mismatch")
    date = datetime.fromisoformat(obj["committer"]["date"])
    if not date.tzinfo:
        raise ValueError("Missing timezone")
    return dict(commit=sha, committed_at=date.isoformat())


def collect(client, t, now):
    evidence = {}

    def read(name, func, *args):
        try:
            evidence[name] = dict(status="verified", **func(client, t, *args))
        except httpx.HTTPStatusError as exc:
            evidence[name] = dict(status="HTTP " + str(exc.response.status_code))
        except (
            httpx.HTTPError,
            ValueError,
            KeyError,
            IndexError,
            AttributeError,
            TypeError,
            OverflowError,
            RecursionError,
        ):
            evidence[name] = dict(status="unavailable")

    read("kubernetes", deployment)
    read("prometheus", ratio, now)
    sha = evidence["kubernetes"].get("revision")
    if sha:
        read("github", revision, sha)
    else:
        evidence["github"] = dict(status="no deployed revision")
    return evidence
