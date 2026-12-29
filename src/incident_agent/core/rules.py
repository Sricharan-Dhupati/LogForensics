"""Validate a measured condition against an independently retrieved constraint."""

from math import isfinite

import networkx as nx

from incident_agent.core.models import Diagnosis, Hypothesis, Incident

DOMAINS = {
    "config": "configuration",
    "contract": "data quality",
    "policy": "permissions",
    "quota": "rate limiting",
    "capacity": "capacity",
}


def numeric(x):
    return type(x) in (float, int) and isfinite(x)


def breached(value, rule):
    if not numeric(value) or not numeric(rule.get("limit")):
        return None
    if rule.get("operator") == "max":
        return value > rule["limit"]
    if rule.get("operator") == "min":
        return value < rule["limit"]
    return None


def assess(facts):
    run = facts.get("run")
    if not run:
        return {}, ["Run observation"]
    event = run.record
    metric = event.get("metric")
    value = event.get("value")
    candidates = [
        e
        for name, e in facts.items()
        if name in DOMAINS and metric and e.record.get("metric") == metric
    ]
    sample = facts.get("metrics")
    missing = []
    if not sample or not (
        sample.timestamp <= run.timestamp
        and sample.record.get("metric") == metric
        and numeric(value)
        and sample.record.get("value") == value
    ):
        missing.append("Independent measurement agreeing with run")
    if len(candidates) != 1 or candidates[0].timestamp > run.timestamp:
        missing.append("One effective policy for the observed metric")
    if missing:
        return {}, missing
    rule = candidates[0]
    violation = breached(value, rule.record)
    if violation is None or rule.timestamp > sample.timestamp:
        return {}, ["Valid limit effective before measurement"]
    if not violation and event.get("state") == "failed":
        return {}, ["Failure mechanism beyond the compliant measurement"]
    result = dict(
        component=metric,
        source=rule.source,
        breach=violation,
        value=value,
        limit=rule.record["limit"],
        operator=rule.record["operator"],
    )
    previous = facts.get("history")
    if (
        previous
        and previous.timestamp < rule.timestamp
        and previous.record.get("metric") == metric
        and previous.record.get("operator") == rule.record["operator"]
        and breached(previous.record.get("value"), previous.record) is False
    ):
        result["previous_limit"] = previous.record["limit"]
        result["would_pass_old_limit"] = not breached(value, previous.record)
    return result, []


def diagnose_metrics(signal, state, settings, planner):
    facts = state["facts"]
    checks, missing = assess(facts)
    if set(state["available"]).intersection(DOMAINS):
        checks, missing = {}, ["Budget exhausted before checking all candidate policies"]
    event = facts["run"].record if "run" in facts else {}
    if event.get("state") == "alert":
        missing = [
            "Correlate original events with a run, independent telemetry and effective controls before assigning a cause"
        ]
    violation = checks.get("breach")
    failed = event.get("state") == "failed"
    healthy = event.get("state") == "success" and violation is False
    confirmed = failed or violation is True
    graph = nx.DiGraph()
    graph.add_node(signal.service)
    if "dependencies" in facts:
        graph.add_edges_from(facts["dependencies"].record["edges"])
    affected = sorted(nx.descendants(graph, signal.service)) if confirmed else []
    status = "confirmed" if confirmed else "false_alarm" if healthy else "inconclusive"
    incident = Incident(
        status=status,
        severity=("high" if affected else "medium")
        if confirmed
        else "none"
        if healthy
        else "unknown",
        domain=DOMAINS[checks["source"]] if violation else "none" if healthy else "unknown",
    )
    cause = None
    chain = []
    cited = [
        facts[n].id
        for n in (
            "run",
            "metrics",
            checks.get("source"),
            "history" if "previous_limit" in checks else None,
        )
        if n in facts
    ]
    hypotheses = []
    if violation:
        cause = f"{checks['component']} measured {checks['value']}, violating the {checks['source']} {checks['operator']} of {checks['limit']}."
        chain = [
            cause,
            f"{signal.service}: "
            + (
                "execution failed"
                if failed
                else "successful execution produced out-of-contract data"
            ),
        ]
        if "previous_limit" in checks:
            changed = checks["would_pass_old_limit"]
            hypotheses = [
                Hypothesis(
                    explanation=label,
                    assessment="supported" if match else "weakened",
                    citations=cited,
                )
                for label, match in [
                    ("Limit change explains the new violation", changed),
                    ("Observed value would also violate prior limit", not changed),
                ]
            ]
    for idea in state.get("ideas", []):
        hypotheses.append(Hypothesis(explanation=idea, assessment="open", citations=[]))
    return Diagnosis(
        signal=signal,
        incident=incident,
        backend=settings.IA_LLM,
        model=settings.IA_MODEL if planner else "local rules",
        confidence="high"
        if healthy or violation and "previous_limit" in checks
        else "medium"
        if violation
        else "low",
        cause=cause,
        chain=chain,
        hypotheses=hypotheses,
        checks=checks,
        missing=missing,
        timeline=sorted(facts.values(), key=lambda e: e.timestamp),
        affected=affected,
        usage=state["usage"],
        citations=cited,
        trace=state["trace"]
        + [
            "Verified metric violation"
            if violation
            else "Compliant successful run"
            if healthy
            else "Cause withheld"
        ],
    )
