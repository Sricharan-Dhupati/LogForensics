"""Matched synthetic benchmark. Expectations never enter planner context."""

import argparse
import json
import math
from pathlib import Path
from time import perf_counter

from incident_agent.config import Settings
from incident_agent.connectors.fixtures import Fixture
from incident_agent.core.llm import Gemini
from incident_agent.graph.build import PlannerUnavailable, investigate
from incident_agent.review.proposals import recommend

SAMPLE = {"capacity-crossed", "contract-silent", "quota-conflict"}
FAMILIES = [
    ("capacity", "capacity", "heap_mb", "max"),
    ("contract", "data quality", "valid_pct", "min"),
    ("quota", "rate limiting", "requests", "max"),
    ("config", "configuration", "workers", "max"),
    ("policy", "permissions", "write_granted", "min"),
]
VARIANTS = [
    "crossed",
    "silent",
    "boundary",
    "healthy",
    "missing",
    "conflict",
    "late",
    "ambiguous",
    "unrelated",
    "cycle",
    "compliant_failure",
    "missing_rule",
]


def suite():
    for i, (kind, domain, metric, op) in enumerate(FAMILIES):
        limit = [512, 95, 300, 8, 1][i]
        delta = 1 if op == "max" else -1
        for variant in VARIANTS:
            name = kind + "-" + variant
            healthy = variant in ("boundary", "healthy")
            known = variant in ("crossed", "silent", "cycle")
            value = limit + delta
            if variant == "boundary":
                value = limit
            if variant in ("healthy", "compliant_failure"):
                value = limit - delta
            service = "worker_" + str(i)
            records = {}

            def add(key, t, records=records, **data):
                records[key] = {"ts": f"2026-03-10T09:0{t}:00Z", "data": data}

            add(
                "run",
                5,
                state="success" if healthy or variant == "silent" else "failed",
                metric=metric,
                value=value,
            )
            if variant != "missing":
                add("metrics", 4, metric=metric, value=value if variant != "conflict" else limit)
            if variant != "missing_rule":
                add(
                    kind,
                    6 if variant == "late" else 2,
                    metric="other" if variant == "unrelated" else metric,
                    operator=op,
                    limit=limit,
                )
            if variant == "ambiguous":
                add(
                    "quota" if kind != "quota" else "config",
                    1,
                    metric=metric,
                    operator=op,
                    limit=limit,
                )
            edges = [[service, "sink"]]
            if variant == "cycle":
                edges.append(["sink", service])
            add("dependencies", 1, edges=edges)
            signal = dict(
                service=service,
                run_id=f"run-{i}-{VARIANTS.index(variant)}",
                observed_at=records["run"]["ts"],
            )
            yield (
                name,
                dict(signal=signal, records=records),
                dict(
                    incident=not healthy,
                    domain=domain if known else None,
                    metric=metric if known else None,
                    rule=kind,
                ),
            )


def score(name, data, truth, mode, settings, planner=None):
    source = Fixture(data)
    start = perf_counter()
    row = dict(
        case=name,
        mode=mode,
        expected=truth,
        detected=False,
        domain=None,
        component=None,
        error=None,
    )
    if mode == "keyword":
        run = data["records"]["run"]["data"]
        row["detected"] = run["state"] in ("error", "failed", "fatal")
    else:
        try:
            report = investigate(source.signal, source, settings, planner)
        except PlannerUnavailable as exc:
            row["error"] = str(exc)
        else:
            options, _ = recommend(report)
            evidence = {e.id: e.source for e in report.timeline}
            refs = (
                report.citations
                + [c for h in report.hypotheses for c in h.citations]
                + [c for o in options for c in o.refs]
            )
            sources = {evidence.get(c) for c in report.citations}
            required = {"run", "metrics", truth["rule"]} if truth["domain"] else {"run"}
            row.update(
                detected=report.incident.status == "confirmed",
                domain=report.incident.domain if report.cause else None,
                component=report.checks.get("component") if report.cause else None,
                valid_refs=sum(c in evidence for c in refs),
                refs=len(refs),
                supported=required <= sources,
                options=len(options),
                usage=report.usage.model_dump(),
            )
    row["ms"] = round(1000 * (perf_counter() - start), 3)
    row["correct"] = row["domain"] == truth["domain"] and row["component"] == truth["metric"]
    row["pass"] = (
        not row["error"]
        and row["detected"] == truth["incident"]
        and (
            mode == "keyword"
            or (
                row["correct"]
                and row["supported"]
                and row["valid_refs"] == row["refs"]
                and (truth["domain"] or not row["options"])
            )
        )
    )
    return row


def summary(rows):
    def pct(a, b):
        return round(100 * a / b, 2) if b else None

    tp = sum(r["detected"] and r["expected"]["incident"] for r in rows)
    detected = sum(r["detected"] for r in rows)
    positive = sum(r["expected"]["incident"] for r in rows)
    known = [r for r in rows if r["expected"]["domain"]]
    durations = sorted(r["ms"] for r in rows)
    usages = [r["usage"] for r in rows if "usage" in r]

    def total(field):
        values = [u[field] for u in usages]
        return sum(values) if len(values) == len(rows) and None not in values else None

    return dict(
        n=len(rows),
        passed=sum(bool(r["pass"]) for r in rows),
        errors=sum(bool(r["error"]) for r in rows),
        precision=pct(tp, detected),
        recall=pct(tp, positive),
        false_positives=detected - tp,
        diagnosable=len(known),
        cause_accuracy=pct(sum(r["correct"] for r in known), len(known))
        if rows[0]["mode"] != "keyword"
        else None,
        valid_refs=pct(
            sum(r.get("valid_refs", 0) for r in rows), sum(r.get("refs", 0) for r in rows)
        ),
        source_coverage=pct(sum(r.get("supported", False) for r in rows), len(rows))
        if usages
        else None,
        unsupported=sum(
            r.get("options", 0)
            for r in rows
            if not r["correct"]
            or not r["expected"]["domain"]
            or not r.get("supported")
            or r.get("valid_refs") != r.get("refs")
        ),
        p50_ms=durations[math.ceil(len(rows) * 0.5) - 1],
        p95_ms=durations[math.ceil(len(rows) * 0.95) - 1],
        model_calls=total("model_calls"),
        retries=total("retries"),
        tokens=total("tokens"),
        tools=total("calls"),
        estimated_usd=total("estimated_usd"),
    )


def run(live=False):
    settings = Settings(IA_LLM="mock", IA_MAX_ITERATIONS=5, IA_MAX_TOOL_CALLS=25)
    cases = list(suite())
    groups = {
        mode: [score(*case, mode, settings) for case in cases] for mode in ["keyword", "offline"]
    }
    if live:
        settings = Settings(
            IA_LLM="gemini", IA_STRICT=True, IA_MAX_ITERATIONS=5, IA_MAX_TOOL_CALLS=25
        )
        planner = Gemini(settings)
        try:
            for mode in ("keyword", "offline"):
                groups[mode + " sample"] = [r for r in groups[mode] if r["case"] in SAMPLE]
            groups["gemini sample"] = [
                score(*case, "gemini", settings, planner) for case in cases if case[0] in SAMPLE
            ]
        finally:
            planner.close()
    return dict(
        model=settings.IA_MODEL if live else None,
        rate=settings.IA_USD_PER_MILLION,
        summary={key: summary(rows) for key, rows in groups.items()},
        groups=groups,
    )


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--live", action="store_true")
    report = run(parser.parse_args().live)
    path = Path("outputs/benchmarks.json")
    path.parent.mkdir(exist_ok=True)
    tmp = path.with_suffix(".tmp")
    tmp.write_text(json.dumps(report, indent=2, allow_nan=False), encoding="utf8")
    tmp.replace(path)
    print(json.dumps(report["summary"], indent=2))
    if any(
        not r["pass"] for rows in report["groups"].values() for r in rows if r["mode"] != "keyword"
    ):
        raise SystemExit(1)
