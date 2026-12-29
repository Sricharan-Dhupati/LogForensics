"""Advisory only. Never changes a saved review, grants approval or executes actions."""

import os
import ssl
from datetime import datetime, timezone

import httpx

from incident_agent.connectors.enterprise import collect
from incident_agent.connectors.uploads import load_upload
from incident_agent.core.models import ToolRequest


def assess(signal, t, now, evidence):
    target = f"{t.namespace}/{t.deployment}"
    result = dict(
        service=signal.service,
        target=target,
        repository=t.repository,
        checked_at=now.isoformat(),
        executed=False,
        status="withheld",
        evidence=evidence,
        threshold=t.threshold,
    )

    def hold(reason):
        return dict(result, check=reason)

    if not 0 <= (now - signal.observed_at).total_seconds() <= 300:
        return hold(
            "Use a signal from the last five minutes. Current health cannot explain a historical event."
        )
    k, m, g = (evidence[key] for key in ("kubernetes", "prometheus", "github"))
    if k["status"] != "verified":
        return hold("Verify deployment identity, observed generation and read access.")
    if m["status"] != "verified":
        return hold(
            "Check access and require one matching Prometheus series sampled within two minutes."
        )
    if m["error_ratio"] < t.threshold:
        return hold(
            "The error ratio is below threshold. Check recovery and historical metrics before intervening."
        )
    if k["available"] >= k["desired"]:
        return hold(
            "Replicas are available. Investigate upstream dependencies and latency before changing capacity."
        )
    if g["status"] != "verified" or g["commit"] != k["revision"]:
        return hold("Verify the deployed revision annotation against the mapped repository.")
    if datetime.fromisoformat(g["committed_at"]) > signal.observed_at:
        return hold("This revision postdates the signal. Reconcile rollout history first.")
    missing = k["desired"] - k["available"]
    common = dict(
        result,
        status="advisory",
        risk="high",
        approval="Service owner approval required outside this desk.",
        validation=f"Require at least {k['desired']} available replicas and 5xx ratio below {t.threshold:.2%} for two consecutive five-minute windows.",
    )
    if k["stalled"]:
        return dict(
            common,
            action=f"Review rollback of stalled {target} at {g['commit'][:12]} to the last verified healthy release.",
            prerequisite="Confirm rollout onset matches the incident, identify a healthy revision and check schema compatibility and disruption budget.",
            rollback=f"If errors increase, halt the rollback and restore the captured pre-change manifest for {target} through the release controller.",
        )
    return dict(
        common,
        action=f"Review readiness recovery for {target}. {missing} of {k['desired']} replicas unavailable.",
        prerequisite="Check pod events, capacity, probes and disruption budget. Only consider replacing one unhealthy replica at a time if spare capacity exists.",
        rollback="Stop replacements if availability drops. Restore the captured workload configuration and escalate to the service owner.",
    )


def investigate_upload(root, case, mapping):
    source = load_upload(root, case)
    signal = source.signal
    run = source.read(signal, ToolRequest(tool="run"))
    if not run or run[1].get("state") not in ("failed", "alert"):
        return dict(
            status="withheld",
            executed=False,
            evidence={},
            check="Select a failed run or raw alert.",
        )
    t = mapping.get(signal.service)
    if not t:
        return dict(
            status="withheld",
            executed=False,
            evidence={},
            check="No exact service mapping. Configure enterprise.json on the desk host.",
        )
    now = datetime.now(timezone.utc)
    evidence = {}
    if not 0 <= (now - signal.observed_at).total_seconds() <= 300:
        return assess(signal, t, now, evidence)
    tls = ssl.create_default_context()
    if ca := os.environ.get("IA_ENTERPRISE_CA"):
        tls.load_verify_locations(cafile=ca)
    with httpx.Client(timeout=3, trust_env=False, verify=tls) as client:
        evidence = collect(client, t, now)
    return assess(signal, t, datetime.now(timezone.utc), evidence)
