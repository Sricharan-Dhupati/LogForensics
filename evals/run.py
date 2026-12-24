"""Offline benchmark. Expected answers never cross the connector boundary."""

import json
from pathlib import Path
from tempfile import TemporaryDirectory

from incident_agent.app.simulator import simulate
from incident_agent.config import Settings
from incident_agent.connectors.fixtures import Fixture
from incident_agent.connectors.local import Local
from incident_agent.graph.build import investigate


def evaluate():
    rows = []
    settings = Settings(IA_LLM="mock", IA_MAX_TOOL_CALLS=25, IA_MAX_ITERATIONS=5)

    def score(case, d, expected):
        ids = {e.id for e in d.timeline}
        refs = d.citations + [ref for h in d.hypotheses for ref in h.citations]
        component = d.checks.get("component") if d.cause else None
        if d.cause and d.checks.get("missing_now"):
            component = d.checks["missing_now"][0]
        actual = {**d.incident.model_dump(), "component": component}
        valid = bool(refs) and set(refs) <= ids
        rows.append(
            {
                "case": case,
                **actual,
                "cited": valid,
                "tools": d.usage.calls,
                "tokens": d.usage.tokens,
                "confidence": d.confidence,
                "pass": actual == expected
                and valid
                and bool(d.cause) == bool(expected["component"]),
            }
        )

    for case, expected in json.loads(Path("evals/expected/cases.json").read_text()).items():
        source = Fixture.load(case)
        score(case, investigate(source.signal, source, settings), expected)
    with TemporaryDirectory() as folder:
        for healthy in (True, False):
            path = Path(folder) / f"{healthy}.db"
            signal = simulate(path, healthy)
            expected = (
                dict(domain="none", severity="none", status="false_alarm", component=None)
                if healthy
                else dict(
                    domain="schema incompatibility",
                    severity="high",
                    status="confirmed",
                    component="delivery_status",
                )
            )
            score(
                "sql-healthy" if healthy else "sql-failure",
                investigate(signal, Local(path), settings),
                expected,
            )
    from evals.challenge import challenges

    for label, data, expected in challenges():
        source = Fixture(data)
        score("challenge-" + label, investigate(source.signal, source, settings), expected)
    return rows


if __name__ == "__main__":
    rows = evaluate()
    print(json.dumps(rows, indent=2))
    raise SystemExit(int(not all(r["pass"] for r in rows)))
