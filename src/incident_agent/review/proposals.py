"""Select conservative text-only proposals using verified evidence, never model prose."""

import re
from typing import Literal

from pydantic import Field

from incident_agent.core.models import Contract, Diagnosis
from incident_agent.core.rules import breached
from incident_agent.core.verify import parse_projection


class Option(Contract):
    title: str
    target: str = ""
    proposed_change: str = ""
    rationale: str
    risk: Literal["low", "medium", "high"]
    impact: str
    validation: str
    rollback: str
    verification: Literal["predicted", "unverified"]
    prediction: str
    refs: list[str] = Field(min_length=1)


def destructive(text):
    return bool(
        re.search(
            r"(?i)\b(drop|delete|truncate|purge|wipe|erase|destroy|disable authentication|grant admin|rm\s+-[a-z]*r[a-z]*)\b",
            text,
        )
    )


# Title, trade-off, validation and recovery for an engineer to review.
GUIDES = {
    "schema incompatibility": [
        (
            "Expose a backward-compatible alias",
            "Keep both names available after the producer confirms equivalent types and semantics.",
            "Compare field types, null rates and sample values for both consumer versions.",
            "Restore the previous view definition and keep new consumers on the current field.",
        ),
        (
            "Migrate the affected query",
            "Avoid a producer change at the cost of a consumer rollout.",
            "Compare output schema and row counts in an isolated copy, including dependent reports.",
            "Restore the last compatible query and source version as a pair.",
        ),
    ],
    "SQL transformation": [
        (
            "Restore the last successful projection",
            "Limit the change to the affected transformation.",
            "Check the previous field list against the contract and compare sample results.",
            "Return to the captured SQL revision and hold publication of invalid output.",
        ),
        (
            "Correct the field mapping",
            "Retain other edits after confirming the intended column with the owner.",
            "Verify field lineage and run contract checks on a copy.",
            "Restore the prior mapping and flag any affected output for review.",
        ),
    ],
    "permissions": [
        (
            "Review the minimum required permission",
            "Scope the proposed grant to the verified principal, resource and operation. Confirm ownership first.",
            "Verify the intended operation and a denied control in a test policy simulator.",
            "Restore the captured policy binding and verify effective permissions.",
        ),
        (
            "Use an existing authorized service identity",
            "Avoid broad grants only if the workload owner confirms the identity is appropriate.",
            "Verify allowed scope and audit attribution in staging.",
            "Restore the original identity binding.",
        ),
    ],
    "configuration": [
        (
            "Evaluate restoring the previous resource limit",
            "Confirm capacity and budget before widening the limit.",
            "Replay a representative workload in staging and check peak use, latency and headroom.",
            "Restore the captured current cap and hold the affected workload if pressure returns.",
        ),
        (
            "Reduce batch size",
            "Lower peak usage at the possible cost of throughput.",
            "Measure peak usage, completion time and record counts on sample batches.",
            "Restore batch sizing and reconcile unfinished work.",
        ),
    ],
    "data quality": [
        (
            "Isolate suspect batches before publication",
            "Protect consumers from invalid values while preserving original records.",
            "Compare null counts, record totals and freshness against the effective contract.",
            "Restore the earlier publication rule and retain the affected batch for reconciliation.",
        ),
        (
            "Correct upstream field mapping",
            "Consider only after confirming the source of invalid records.",
            "Compare source and transformed samples, then check the contract again.",
            "Restore the previous mapping and isolate the affected output.",
        ),
    ],
    "rate limiting": [
        (
            "Bound retries and respect the provider window",
            "Spread requests using jitter and honor Retry-After if present.",
            "Check request rates, duplicate side effects and backlog age under a simulated window.",
            "Restore the previous retry policy with a bounded queue.",
        ),
        (
            "Queue non-urgent requests",
            "Trade freshness for fewer bursts.",
            "Confirm queue retention and delivery deadlines at peak volume.",
            "Restore the previous scheduling weights and reconcile queued requests.",
        ),
    ],
    "capacity": [
        (
            "Throttle producers within the available capacity",
            "Reduce queue pressure while preserving work.",
            "Check queue depth, oldest item age and total throughput under load.",
            "Restore the previous intake policy gradually while monitoring pressure.",
        ),
        (
            "Evaluate extra consumer capacity",
            "Confirm the downstream bottleneck and cost before scaling.",
            "Test throughput and ordering with a small staging load.",
            "Return to the previous worker count and reconcile outstanding items.",
        ),
    ],
    "routing": [
        (
            "Evaluate the previous route",
            "Confirm the previous endpoint is still healthy before considering a traffic shift.",
            "Compare both routes using isolated health probes and a read-only sample.",
            "Restore the recorded route weights and check error rates.",
        ),
        (
            "Isolate traffic to the affected endpoint",
            "Contain propagation while endpoint health is investigated.",
            "Verify a healthy alternative and compare latency and status codes in staging.",
            "Restore the captured routing table and verify request continuity.",
        ),
    ],
    "dependency": [
        (
            "Propose a bounded circuit breaker",
            "Limit repeated calls to an unhealthy dependency without losing requests.",
            "Check failure thresholds and recovery using a simulated upstream outage.",
            "Restore the original thresholds after confirming upstream recovery.",
        ),
        (
            "Defer non-critical dependent work",
            "Preserve critical calls while accepting increased queue age.",
            "Confirm replay safety and measure delay under controlled failures.",
            "Restore the prior scheduling policy and reconcile queued work.",
        ),
    ],
}


def predict(report, records):
    c = report.checks
    domain = report.incident.domain
    if domain == "schema incompatibility":
        old = set(records["previous"]["columns"])
        current = set(records["schema"]["columns"])
        removed = old - current
        added = current - old
        if len(removed) == len(added) == 1 and removed == set(c["missing_now"]):
            name = next(iter(removed))
            projection = parse_projection(records["query"]["sql"])
            if projection and projection[1] <= {v.lower() for v in (current | removed)}:
                return f"Adding {name} as an alias for {next(iter(added))} resolves the projected names. Value equivalence remains unverified."
    if domain == "SQL transformation":
        previous = parse_projection(records["history"]["sql"])
        if previous and previous[1] <= {v.lower() for v in records["schema"]["columns"]}:
            return "All names in the previous projection resolve against the current schema. Result values were not tested."
    if (
        domain == "configuration"
        and c.get("would_pass_old_limit")
        and breached(c["value"], records["history"]) is False
    ):
        return f"Observed {c['value']} fits the earlier {c['previous_limit']} limit. Capacity under future load remains unknown."
    return None


def recommend(report: Diagnosis):
    records = {e.source: e.record for e in report.timeline}
    known = {e.id for e in report.timeline}
    domain = report.incident.domain
    if report.incident.status == "false_alarm":
        return [], ["Monitor the next scheduled run. No remediation required."]
    if (
        not report.cause
        or report.confidence == "low"
        or domain not in GUIDES
        or not report.citations
        or not set(report.citations) <= known
        or report.incident.status != "confirmed"
    ):
        return [], report.missing or [
            "Collect independent evidence and verify the failure mechanism."
        ]
    prediction = predict(report, records)
    affected = ", ".join([report.signal.service, *report.affected])
    refs = list(
        dict.fromkeys(
            report.citations + [e.id for e in report.timeline if e.source == "dependencies"]
        )
    )
    options = []

    exposure = {
        "schema incompatibility": "Existing readers could receive mismatched values.",
        "SQL transformation": "Downstream output columns could change.",
        "configuration": "Throughput and resource costs could change.",
        "rate limiting": "Delayed delivery or duplicate retries could affect freshness.",
        "permissions": "Incorrect scope could expose data to additional identities.",
        "data quality": "Holding bad rows can delay complete reports.",
        "capacity": "A faster producer may overwhelm downstream processing.",
        "routing": "Traffic shifts could propagate failures to another endpoint.",
        "dependency": "Deferring requests increases recovery backlog.",
    }
    for i, (title, tradeoff, validation, rollback) in enumerate(GUIDES[domain]):
        check = prediction if i == 0 else None
        target = report.signal.service
        component = report.checks.get("component") or report.checks.get("table")
        if component:
            target += f" / {component}"
        change = title + ". " + validation
        if domain == "configuration" and i == 0 and check:
            c = report.checks
            change = (
                f"Stage a change to {c['component']} from {c['limit']} to {c['previous_limit']} "
                f"for {report.signal.service} only. Confirm headroom before rollout."
            )
        elif domain == "data quality" and i == 0:
            change = f"Hold batch {report.signal.run_id} from publication and preserve the original rows for validation."
        options.append(
            Option(
                title=title,
                target=target,
                proposed_change=change,
                rationale=report.cause + " " + tradeoff,
                impact=f"{affected}. {exposure[domain]}",
                risk="high"
                if domain in ("permissions", "routing") or (not check and len(report.affected) > 1)
                else "medium",
                validation=validation,
                rollback=rollback,
                refs=refs,
                verification="predicted" if check else "unverified",
                prediction=check or "Requires isolated testing. No operational changes made.",
            )
        )
    if any(destructive(o.model_dump_json()) for o in options):
        return [], ["Potentially destructive content flagged. Obtain a safety review."]
    return options, list(report.missing)
