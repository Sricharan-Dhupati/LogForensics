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
from incident_agent.core.verify import compare


class State(TypedDict, total=False):
    available: list[str]
    facts: dict[str, Evidence]
    trace: list[str]
    usage: UsageMetrics
    report: Diagnosis


def investigate(signal: Signal, connector: Connector, settings, planner=None) -> Diagnosis:
    if settings.IA_LLM == "gemini" and planner is None:
        raise ValueError("Missing live planner")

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
            result = connector.read(signal, ToolRequest(tool=name))
            if result is None:
                trace.append(f"{name} unavailable")
                continue
            ts, data = result
            item = Evidence(id=f"E{usage.calls:02}", timestamp=ts, source=name, record=mask(data))
            if item.timestamp > signal.observed_at:
                trace.append(f"{name} discarded after alert time")
                continue
            facts[name] = item
            trace.append(f"{item.id} retrieved {name}")
        return dict(facts=facts, usage=usage, available=available, trace=trace)

    def status(state):
        run = state["facts"].get("run")
        return run.record.get("state") if run else None

    def route(state):
        u = state["usage"]
        if (
            status(state) == "failed"
            and state["available"]
            and u.iterations < settings.IA_MAX_ITERATIONS
            and u.calls < settings.IA_MAX_TOOL_CALLS
        ):
            return "gather"
        return "diagnose"

    def gather(state):
        u = state["usage"].model_copy()
        u.iterations += 1
        facts = state["facts"]
        kind = (
            "column resolution"
            if "no such column" in facts["run"].record.get("error", "").lower()
            else "execution"
        )
        available = state["available"]
        trace = state["trace"].copy()
        if u.iterations == 1:
            trace.append(f"Test schema drift and query edits against {kind} failure")
        choices = []
        if planner:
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
                u.tokens = None
                trace.append("Planner error: " + type(exc).__name__ + "; using local selection")
        order = (
            ["query", "schema", "previous", "history", "dependencies"]
            if kind == "column resolution"
            else ["dependencies", "history", "query", "schema", "previous"]
        )
        valid = [x for x in choices if x in available]
        if planner and not valid:
            trace.append("No valid planner choices; local fallback")
        names = list(dict.fromkeys(valid + [x for x in order if x in available]))[:2]
        return collect({**state, "usage": u, "trace": trace}, names)

    def diagnose(state):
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
            if verified:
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
            domain="schema incompatibility"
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
    return graph.compile().invoke(
        {
            "facts": {},
            "trace": [],
            "usage": UsageMetrics(),
            "available": ["run", "query", "schema", "previous", "history", "dependencies"],
        }
    )["report"]
