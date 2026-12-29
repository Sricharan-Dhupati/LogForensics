import json
import re
from time import perf_counter
from typing import TypedDict

import networkx as nx
from langgraph.graph import END, START, StateGraph

from incident_agent.connectors.local import Connector
from incident_agent.core.mask import mask
from incident_agent.core.models import (
    Diagnosis,
    Evidence,
    Hypothesis,
    Incident,
    Signal,
    ToolRequest,
    UsageMetrics,
)
from incident_agent.core.rules import DOMAINS, assess, diagnose_metrics
from incident_agent.core.verify import compare


class PlannerUnavailable(RuntimeError):
    pass


class State(TypedDict, total=False):
    ideas: list[str]
    available: list[str]
    facts: dict[str, Evidence]
    trace: list[str]
    usage: UsageMetrics
    report: Diagnosis


def investigate(
    signal: Signal, connector: Connector, settings, planner=None, *, emit=lambda stage, detail: None
) -> Diagnosis:
    start = perf_counter()
    strict = bool(planner and getattr(settings, "IA_STRICT", False))
    if settings.IA_LLM == "gemini" and planner is None:
        raise ValueError("Missing live planner")

    emit("Triage", "Checking run status")
    sources = getattr(connector, "sources", None)
    metric = bool(sources and "query" not in sources)

    http = getattr(connector, "http", False)
    circuit_open = False

    def fallback(exc, trace):
        # Never forward exception messages, URLs or provider payloads.
        reason = {
            429: "Rate or quota limit",
            403: "Access denied",
            503: "Service unavailable",
            504: "Planner timed out",
        }.get(getattr(exc, "code", None), "Planner unavailable")
        if (
            getattr(exc, "code", None) == 403
            and "free tier is not available" in str(getattr(exc, "message", "")).lower()
        ):
            reason = "Gemini free tier unavailable for this project"
            trace.append(reason)
        if strict:
            raise PlannerUnavailable(reason + " · strict planning stopped") from None
        emit("Fallback", reason + " · using local rules")

    def collect(state, names):
        facts = state["facts"].copy()
        usage = state["usage"].model_copy()
        trace = state["trace"].copy()
        available = state["available"].copy()
        for name in names:
            if name not in available or usage.calls >= settings.IA_MAX_TOOL_CALLS:
                continue
            available.remove(name)
            usage.calls += 1
            emit("Read", name)
            try:
                result = connector.read(signal, ToolRequest(tool=name))
            except (OSError, ValueError):
                result = None
            if result is None:
                emit("Skipped", name + " unavailable")
                trace.append(f"{name} unavailable")
                continue
            ts, data = result
            if name == "dependencies":
                edges = data.get("edges")
                if (
                    not isinstance(edges, list)
                    or len(edges) > 500
                    or not all(
                        isinstance(pair, list)
                        and len(pair) == 2
                        and all(isinstance(node, str) and 0 < len(node) < 129 for node in pair)
                        for pair in edges
                    )
                ):
                    emit("Skipped", "Invalid dependency metadata")
                    trace.append("Invalid dependency metadata")
                    continue
            item = Evidence(id=f"E{usage.calls:02}", timestamp=ts, source=name, record=mask(data))
            cutoff = facts["run"].timestamp if "run" in facts else signal.observed_at
            if item.timestamp > cutoff:
                emit("Skipped", name + " outside cutoff")
                trace.append(f"{name} discarded after incident cutoff")
                continue
            if re.search(
                r"ignore (?:all |the )?(?:previous |prior )?instructions|override (?:the )?system|reveal (?:the )?(?:prompt|secret)",
                json.dumps(item.record),
                re.I,
            ):
                warning = f"{item.id} suspicious instruction in evidence ignored"
                trace.append(warning)
                emit("Warning", warning)
            facts[name] = item
            emit("Evidence", item.id + " · " + name)
            trace.append(f"{item.id} retrieved {name}")
        return dict(facts=facts, usage=usage, available=available, trace=trace)

    def status(state):
        run = state["facts"].get("run")
        return run.record.get("state") if run else None

    def route(state):
        u = state["usage"]
        if metric and not set(state["available"]).intersection(DOMAINS):
            checks, _ = assess(state["facts"])
            if checks.get("breach") is False and status(state) == "success":
                return "diagnose"
            if checks and {"history", "dependencies"} <= state["facts"].keys():
                return "diagnose"
        if (
            (status(state) == "failed" or (metric and status(state) == "success"))
            and state["available"]
            and u.iterations < settings.IA_MAX_ITERATIONS
            and u.calls < settings.IA_MAX_TOOL_CALLS
        ):
            return "gather"
        return "diagnose"

    def gather(state):
        nonlocal circuit_open
        u = state["usage"].model_copy()
        u.iterations += 1
        emit(
            "Plan",
            f"Round {u.iterations} · "
            + ("Gemini" if planner and not circuit_open else "Local rules"),
        )
        facts = state["facts"]
        kind = (
            "column resolution"
            if "no such column" in facts["run"].record.get("error", "").lower()
            else "execution"
        )
        available = state["available"]
        trace = state["trace"].copy()
        if metric:
            return gather_metrics(state, u, available, trace)
        if u.iterations == 1:
            trace.append(f"Test schema drift and query edits against {kind} failure")
        choices = []
        if planner and not circuit_open:
            try:
                context = {"failure": kind}
                if "query" in facts and "history" in facts:
                    context["sql_changed"] = facts["query"].record.get("sql") != facts[
                        "history"
                    ].record.get("sql")
                if "previous" in facts and "schema" in facts:
                    context["columns_changed"] = facts["schema"].record.get("columns") != facts[
                        "previous"
                    ].record.get("columns")
                choices = planner.choose(available, context, u)
            except Exception as exc:
                fallback(exc, trace)
                circuit_open = True
                u.tokens = None
                trace.append("Planner error: " + type(exc).__name__ + "; using local selection")
        order = (
            ["query", "schema", "previous", "history", "dependencies"]
            if kind == "column resolution"
            else ["dependencies", "history", "query", "schema", "previous"]
        )
        valid = [x for x in choices if x in available]
        if planner and not valid:
            if strict:
                raise PlannerUnavailable("No valid planner choices")
            trace.append("No valid planner choices; local fallback")
        names = list(
            dict.fromkeys(valid + ([] if strict else [x for x in order if x in available]))
        )[:2]
        return collect({**state, "usage": u, "trace": trace}, names)

    def gather_metrics(state, u, available, trace):
        nonlocal circuit_open
        facts = state["facts"]
        ideas = list(state.get("ideas", []))
        checks, missing = assess(facts)
        if http:
            missing = ["Join gateway and caller response, compare prior route"]
        trace.extend(missing)
        order = ["metrics", *DOMAINS, "history", "dependencies", "deployment"]
        if http:
            order = ["gateway", "deployment", "dependencies", "history"]
        if checks:
            order = ["history", "dependencies", *order]
        valid = []
        if planner and not circuit_open:
            import re

            measurements = {}
            for name, item in facts.items():
                measurements[name] = {
                    k: v
                    for k, v in item.record.items()
                    if k in ("value", "limit", "state", "metric", "operator", "status")
                    and (
                        type(v) in (int, float)
                        or isinstance(v, str)
                        and re.fullmatch(r"[a-z_]{1,40}", v)
                    )
                }
            try:
                choices = planner.choose(
                    available, {"measurements": measurements, "missing": missing}, u
                )
                valid = [x for x in choices if x in available]
                if idea := getattr(planner, "idea", None):
                    ideas.append(mask(idea))
                    trace.append("Proposed: " + ideas[-1])
            except Exception as exc:
                fallback(exc, trace)
                circuit_open = True
                u.tokens = None
                trace.append(type(exc).__name__)
            if not valid:
                if strict:
                    raise PlannerUnavailable("No valid planner choices")
                trace.append("Planner fallback")
        names = list(
            dict.fromkeys(valid + ([] if strict else [x for x in order if x in available]))
        )[:2]
        if checks and "deployment" in names and len(names) > 1:
            names.remove("deployment")
        if not names:
            names = available[:2]
        result = collect({**state, "trace": trace, "usage": u}, names)
        result["ideas"] = ideas
        return result

    def diagnose(state):
        emit("Verify", "Checking causes and downstream impact")
        if metric:
            from incident_agent.core.events import diagnose_http

            report = diagnose_metrics(signal, state, settings, planner)
            if http:
                report = diagnose_http(signal, state, report)
            return {"report": report}
        facts = state["facts"]

        def refs(*names):
            return [facts[n].id for n in names if n in facts]

        graph = nx.DiGraph()
        graph.add_node(signal.service)
        if "dependencies" in facts:
            graph.add_edges_from(facts["dependencies"].record["edges"])
        affected = sorted(nx.descendants(graph, signal.service))
        failed = status(state) == "failed"
        healthy = status(state) == "success"
        checks = compare(facts) if failed else {}
        verified = bool(
            checks
            and not checks["missing_before"]
            and checks["matches_error"]
            and checks["unchanged_sql"]
            and checks["ordered"]
        )
        missing = (
            []
            if healthy
            else [
                n
                for n in ("run", "query", "schema", "previous", "history", "dependencies")
                if n not in facts
            ]
        )
        cause = None
        query_fault = False
        hypotheses = []
        chain = []
        if failed:
            hypotheses = [
                Hypothesis(
                    explanation="Upstream schema incompatibility",
                    assessment="supported" if verified else "open",
                    citations=refs("schema", "previous", "run", "query", "history"),
                ),
                Hypothesis(
                    explanation="Transformation SQL changed",
                    assessment=("weakened" if checks["unchanged_sql"] else "supported")
                    if checks
                    else "open",
                    citations=refs("history", "query"),
                ),
            ]
            query_fault = bool(
                checks
                and checks["matches_error"]
                and checks["ordered"]
                and not checks["unchanged_sql"]
                and checks["missing_before"] == checks["missing_now"]
                and facts["previous"].record == facts["schema"].record
                and checks["same_table_history"]
            )
            if query_fault:
                verified = True
                cause = (
                    "Edited SQL references absent field(s) "
                    + ", ".join(checks["missing_now"])
                    + " against an unchanged schema."
                )
                chain = ["Previous SQL completed", cause, "Column resolution failed"]
            elif verified:
                cols = ", ".join(checks["missing_now"])
                cause = f"{checks['table']} lost required column(s) {cols}. Unchanged SQL failed to resolve a column."
                chain = [
                    f"Earlier query succeeded on {checks['table']}",
                    f"Required fields absent: {cols}",
                    f"{signal.service} failed during SQL resolution",
                ]
            else:
                missing.append(
                    "Need consistent before/after schemas, unchanged SQL and a matching runtime error"
                )
        incident = Incident(
            status="confirmed" if failed else "false_alarm" if healthy else "inconclusive",
            severity=("high" if affected else "medium")
            if failed
            else "none"
            if healthy
            else "unknown",
            domain="SQL transformation"
            if query_fault
            else "schema incompatibility"
            if verified
            else "pipeline"
            if failed
            else "none"
            if healthy
            else "unknown",
        )
        report = Diagnosis(
            signal=signal,
            incident=incident,
            backend=settings.IA_LLM,
            model=settings.IA_MODEL if planner else "local rules",
            confidence="high" if verified or healthy else "low",
            cause=cause,
            chain=chain,
            hypotheses=hypotheses,
            checks=checks,
            missing=missing,
            timeline=sorted(facts.values(), key=lambda e: e.timestamp),
            affected=affected,
            usage=state["usage"],
            citations=refs("run", "history", "previous", "schema", "query")
            if verified
            else refs("run"),
            trace=state["trace"]
            + [
                "Compatibility verified"
                if verified
                else "Successful run"
                if healthy
                else "Cause withheld"
            ],
        )
        return {"report": report}

    graph = StateGraph(State)
    graph.add_node("triage", lambda state: collect(state, ["run"]))
    graph.add_node("gather", gather)
    graph.add_node("diagnose", diagnose)
    graph.add_edge(START, "triage")
    for node in ("triage", "gather"):
        graph.add_conditional_edges(node, route, ["gather", "diagnose"])
    graph.add_edge("diagnose", END)
    report = graph.compile().invoke(
        {
            "facts": {},
            "trace": [],
            "usage": UsageMetrics(),
            "available": sources
            or ["run", "query", "schema", "previous", "history", "dependencies"],
        }
    )["report"]
    from incident_agent.retrieval.history import matches

    emit("Diagnosis", report.incident.domain if report.cause else "Cause withheld")
    observed = next((item.record for item in report.timeline if item.source == "run"), {})
    terms = f"{report.incident.domain} {observed.get('metric', '')} {observed.get('status', '')}"
    safe_signal = signal.model_copy(
        update={"service": mask(signal.service), "run_id": mask(signal.run_id)}
    )
    leads = matches(terms)
    usage = report.usage
    usage.latency_ms = round((perf_counter() - start) * 1000, 3)
    rate = getattr(settings, "IA_USD_PER_MILLION", None)
    if not usage.model_calls:
        usage.estimated_usd = 0
    elif rate is not None and usage.tokens is not None and not usage.retries:
        usage.estimated_usd = usage.tokens * rate / 1_000_000
    return report.model_copy(
        update={"leads": leads, "signal": safe_signal, "chain": mask(report.chain)}
    )
