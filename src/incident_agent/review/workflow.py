"""Checkpointed review. The graph has no operational write or execution node."""

import json
import re
from datetime import datetime, timezone
from pathlib import Path
from tempfile import TemporaryDirectory
from typing import Literal, TypedDict

from filelock import FileLock
from langgraph.checkpoint.sqlite import SqliteSaver
from langgraph.graph import END, START, StateGraph
from langgraph.types import Command, interrupt
from pydantic import Field, field_validator

from incident_agent.app.simulator import simulate
from incident_agent.config import Settings
from incident_agent.connectors.fixtures import Fixture
from incident_agent.connectors.local import Local
from incident_agent.connectors.uploads import load_upload
from incident_agent.core.mask import mask
from incident_agent.core.models import Contract, Diagnosis
from incident_agent.graph.build import investigate
from incident_agent.review.proposals import Option, recommend


class Decision(Contract):
    action: Literal["approve", "reject", "revise"]
    version: int = Field(ge=1)
    option: int = Field(default=1, ge=1)
    comment: str = Field(default="", max_length=1000)

    @field_validator("comment")
    @classmethod
    def redact(cls, value):
        return mask(" ".join(value.split()))


class Entry(Decision):
    recorded_at: str


class Package(Contract):
    executed: Literal[False] = False
    case: str
    version: int
    status: Literal["pending", "approved", "rejected", "withheld"]
    report: Diagnosis
    options: list[Option]
    next_checks: list[str]
    history: list[Entry]
    response: str = ""


class State(TypedDict, total=False):
    case: str
    package: dict
    decision: dict
    initial: dict


def quiet(stage, detail):
    pass


def read_again(case, live=False, emit=quiet, root=None):
    from incident_agent.core.llm import Gemini

    settings = Settings(IA_LLM="gemini" if live else "mock")

    def run(signal, source):
        planner = Gemini(settings) if live else None
        try:
            return investigate(signal, source, settings, planner, emit=emit)
        finally:
            if planner:
                planner.close()

    if case == "demo":
        with TemporaryDirectory() as folder:
            path = Path(folder) / "demo.sqlite"
            signal = simulate(path)
            return run(signal, Local(path))
    source = load_upload(root, case) if case.startswith("u") else Fixture.load(case)
    return run(source.signal, source)


def prepare(state, live=False, emit=quiet, root=None):
    prior = state.get("package")
    case = state["case"]
    previous = Package.model_validate(prior) if prior else None
    report = (
        Diagnosis.model_validate(state["initial"])
        if not previous and state.get("initial")
        else read_again(case, live, emit, root)
    )
    emit("Review", "Checking proposal eligibility and risk")
    options, checks = recommend(report)
    history = []
    response = ""
    if previous:
        history = previous.history
        comment = history[-1].comment.lower()
        before = {e.source: e.record for e in previous.report.timeline}
        after = {e.source: e.record for e in report.timeline}
        changed = sorted(k for k in before.keys() | after.keys() if before.get(k) != after.get(k))
        response = (
            "Rechecked "
            + str(len(after))
            + " sources. "
            + ("Changed: " + ", ".join(changed) if changed else "No change in retrieved records.")
        )
        if re.search("impact|downstream|consumer|depend|api", comment):
            response += (
                " Recorded descendants: "
                + (", ".join(report.affected) or "none identified")
                + ". Other consumers remain unverified."
            )
        if "rollback" in comment and len(options) >= history[-1].option:
            response += " Rollback review: " + options[history[-1].option - 1].rollback
        if not re.search("impact|downstream|consumer|depend|api|rollback", comment):
            response += " Review the refreshed evidence against the request manually."
        if (
            report.signal.run_id != previous.report.signal.run_id
            or report.signal.service != previous.report.signal.service
        ):
            options = []
            checks = ["Source identity changed. Open a new investigation."]
    package = Package(
        case=case,
        version=len(history) + 1,
        status="pending" if options else "withheld",
        report=report,
        options=options,
        next_checks=checks,
        history=history,
        response=response,
    )
    return {"package": package.model_dump(mode="json")}


def gate(state):
    # Everything before interrupt is replay safe. Decisions only change local state.
    p = Package.model_validate(state["package"])
    decision = Entry.model_validate(interrupt({"case": p.case, "version": p.version}))
    if decision.version != p.version or decision.option > len(p.options):
        raise ValueError("Stale review or invalid option")
    result = p.model_copy(
        update={
            "history": [*p.history, decision],
            "status": {"approve": "approved", "reject": "rejected", "revise": "pending"}[
                decision.action
            ],
        }
    )
    return {"package": result.model_dump(mode="json"), "decision": decision.model_dump(mode="json")}


def build(saver, live=False, emit=quiet, root=None):
    graph = StateGraph(State)
    graph.add_node("recommend", lambda state: prepare(state, live, emit, root))
    graph.add_node("gate", gate)
    graph.add_edge(START, "recommend")
    graph.add_conditional_edges(
        "recommend", lambda s: "gate" if s["package"]["options"] else END, ["gate", END]
    )
    graph.add_conditional_edges(
        "gate",
        lambda s: "recommend" if s["decision"]["action"] == "revise" else END,
        ["recommend", END],
    )
    return graph.compile(checkpointer=saver)


def write_package(p, root):
    folder = root / p.case / f"v{p.version}"
    folder.mkdir(parents=True, exist_ok=True)
    from incident_agent.reporting.dashboard import export

    export({p.case: p.report}, folder / "replay.html")
    lines = [
        f"# Review {p.case} / v{p.version}",
        f"Status: {p.status}",
        f"Signal: {p.report.signal.service} / {p.report.signal.run_id} at {p.report.signal.observed_at.isoformat()}",
        f"Classification: {p.report.incident.domain} / {p.report.incident.status} / {p.report.incident.severity}",
        "Potential downstream impact: " + (", ".join(p.report.affected) or "None identified"),
        "No changes applied. Human review only.",
        p.report.cause or "No verified cause.",
        f"Confidence: {p.report.confidence}",
        p.response,
    ]
    for i, o in enumerate(p.options, 1):
        lines.extend(
            [
                f"## {i}. {o.title}",
                "Target: " + (o.target or p.report.signal.service),
                "Proposed change: " + (o.proposed_change or o.title),
                o.rationale,
                f"Risk: {o.risk}",
                o.impact,
                f"Check ({o.verification}): {o.prediction}",
                "Validation: " + o.validation,
                "Rollback: " + o.rollback,
                "Evidence: " + ", ".join(o.refs),
            ]
        )
    lines.extend(["## Outstanding checks", *p.next_checks, "## Hypotheses"])
    lines.extend(
        f"- {h.assessment} / {h.explanation} ({', '.join(h.citations)})"
        for h in p.report.hypotheses
    )
    lines.extend(["## Investigation trace", *p.report.trace, "## Evidence"])
    lines.extend(
        f"- {e.id} / {e.timestamp.isoformat()} / {e.source}: {json.dumps(e.record)}"
        for e in p.report.timeline
    )
    lines.append("## Decision log")
    lines.extend(
        f"- {e.recorded_at} v{e.version} {e.action} option {e.option} — {e.comment}"
        for e in p.history
    )
    for ext, content in [("json", p.model_dump_json(indent=2)), ("md", "\n\n".join(lines))]:
        path = folder / ("approval." + ext)
        temp = path.with_suffix(".tmp")
        temp.write_text(content, encoding="utf-8")
        temp.replace(path)


def saved_reviews(root, cases):
    """Read only the status and version of existing threads for the case picker."""
    root = Path(root)
    db = root / "gate.sqlite"
    if not db.is_file():
        return {}
    result = {}
    with (
        FileLock(str(root / "gate.lock"), timeout=15),
        SqliteSaver.from_conn_string(str(db)) as saver,
    ):
        graph = build(saver)
        for case in cases:
            state = graph.get_state({"configurable": {"thread_id": "incident-" + case}})
            if package := state.values.get("package"):
                result[case] = {key: package[key] for key in ("status", "version")}
    return result


def review(case, root, decision=None, initial=None, *, live=False, emit=quiet):
    if not re.fullmatch("demo|[0-9]{2,6}|u[a-f0-9]{20}", case):
        raise ValueError("Unknown incident ID")
    root = Path(root)
    root.mkdir(parents=True, exist_ok=True)
    cfg = {"configurable": {"thread_id": "incident-" + case}}
    with (
        FileLock(str(root / "gate.lock"), timeout=15),
        SqliteSaver.from_conn_string(str(root / "gate.sqlite")) as saver,
    ):
        graph = build(saver, live, emit, root)
        state = graph.get_state(cfg)
        existing = state.values.get("package")
        if initial and existing:
            raise ValueError("Review already exists")
        if decision:
            emit("Decision", "Validating review version")
            if not existing or state.next != ("gate",) or existing["status"] != "pending":
                raise ValueError("No pending decision")
            if decision.version != existing["version"] or decision.option > len(
                existing["options"]
            ):
                raise ValueError("Stale version or option")
            if decision.action == "revise" and not decision.comment:
                raise ValueError("A revision requires feedback")
            entry = Entry(
                **decision.model_dump(), recorded_at=datetime.now(timezone.utc).isoformat()
            )
            graph.invoke(Command(resume=entry.model_dump()), cfg)
        elif state.next == ("recommend",):
            graph.invoke(None, cfg)
        elif not existing:
            graph.invoke(
                {"case": case, "initial": initial.model_dump(mode="json") if initial else {}}, cfg
            )
        else:
            emit("Resume", "Loaded saved review")
        package = Package.model_validate(graph.get_state(cfg).values["package"])
        write_package(package, root)
        return package
