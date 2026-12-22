from incident_agent.core.models import Hypothesis, Incident


def normalize(data):
    """Select only prior observations of the alerting service. Reject ambiguous joins."""
    from pydantic import AwareDatetime, TypeAdapter

    from incident_agent.core.models import Signal

    signal = Signal.model_validate(data["signal"])
    names = {
        "request": "run",
        "gateway": "gateway",
        "route": "deployment",
        "baseline": "history",
        "topology": "dependencies",
    }
    records = {}
    for row in data["events"]:
        if row.get("service") != signal.service or row.get("type") not in names:
            continue
        ts = TypeAdapter(AwareDatetime).validate_python(row["ts"])
        if ts > signal.observed_at:
            continue
        name = names[row["type"]]
        if name in records:
            raise ValueError("Supply one observation of each type per request")
        payload = {
            k: row[k] for k in ("target", "trace", "status", "before", "after", "edges") if k in row
        }
        if name == "run":
            status = row.get("status")
            if not isinstance(status, int) or not 100 <= status <= 599:
                raise ValueError("Invalid HTTP status")
            payload["state"] = "failed" if status >= 400 else "success"
        records[name] = {"ts": ts, "data": payload}
    return {"signal": data["signal"], "records": records}


def diagnose_http(signal, state, report):
    f = state["facts"]
    run = f.get("run")
    gateway = f.get("gateway")
    history = f.get("history")
    deploy = f.get("deployment")
    row = run.record if run else {}
    code = row.get("status")
    linked = bool(
        run
        and gateway
        and all(
            isinstance(row.get(k), str) and "[REDACTED]" not in row[k] for k in ("target", "trace")
        )
        and gateway.timestamp <= run.timestamp
        and all(
            row.get(k) and row[k] == gateway.record.get(k) for k in ("trace", "target", "status")
        )
    )
    changed = bool(
        linked
        and deploy
        and history
        and history.timestamp < deploy.timestamp <= gateway.timestamp
        and history.record.get("status") == 200
        and history.record.get("target")
        and history.record["target"]
        == deploy.record.get("before")
        != deploy.record.get("after")
        == row["target"]
    )
    failed = row.get("state") == "failed"
    domain = "unknown"
    cause = None
    missing = []
    chain = []
    refs = [f[n].id for n in ("run", "gateway") if n in f]
    if linked and failed:
        domain = {403: "permissions", 429: "rate limiting"}.get(
            code, "routing" if changed and code >= 500 else "dependency"
        )
        cause = f"Gateway returned HTTP {code} for {row['target']} on the same request."
        if changed:
            refs.extend([history.id, deploy.id])
            chain.append(
                f"Last healthy endpoint {history.record['target']} was replaced by {row['target']}."
            )
        chain.append(f"{signal.service} propagated HTTP {code}.")
        missing.append("Direct endpoint telemetry to explain the gateway response")
    elif not linked:
        missing.append("Matching caller and gateway trace, endpoint and status")
    incident = Incident(
        status="confirmed" if failed else "false_alarm" if linked else "inconclusive",
        severity=report.incident.severity if failed else "none" if linked else "unknown",
        domain=domain if failed or not linked else "none",
    )
    checks = {
        "matched_request": linked,
        "prior_route_healthy": changed,
        "component": row.get("target") if cause else None,
    }
    ideas = [
        Hypothesis(explanation=q, assessment="open", citations=[]) for q in state.get("ideas", [])
    ]
    return report.model_copy(
        update=dict(
            incident=incident,
            cause=cause,
            chain=chain,
            missing=missing,
            citations=refs,
            checks=checks,
            confidence="medium" if linked else "low",
            hypotheses=ideas,
            trace=report.trace[:-1] + ["Matched request" if linked else "Cause withheld"],
        )
    )
