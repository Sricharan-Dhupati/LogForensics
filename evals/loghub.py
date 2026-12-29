"""Evaluate pinned local Loghub files. Never send logs to a provider."""

import hashlib
import json
import tempfile
from collections import Counter
from pathlib import Path

from incident_agent.connectors.rawlogs import read_line
from incident_agent.connectors.uploads import ingest
from incident_agent.review.workflow import review


def score(lines):
    counts = Counter()
    for line in lines:
        tag, rest = line.split(" ", 1)
        parsed = read_line("- " + rest)
        predicted = bool(parsed and parsed[-1])
        counts[
            "tp"
            if predicted and tag != "-"
            else "fp"
            if predicted
            else "fn"
            if tag != "-"
            else "tn"
        ] += 1
    tp = counts["tp"]
    return dict(
        counts,
        precision=round(tp / max(1, tp + counts["fp"]), 4),
        recall=round(tp / max(1, tp + counts["fn"]), 4),
    )


def evaluate(folder):
    results = {}
    for name in ("BGL", "HDFS", "OpenStack", "Spark"):
        data = (folder / (name + ".log")).read_bytes()
        lines = data.decode().splitlines()
        assert len(lines) == 2000
        with tempfile.TemporaryDirectory() as temp:
            body = json.dumps(dict(text=data.decode(), format="log", save=True))
            preview = ingest(body, temp)
            reports = [review(key, temp) for key in preview["cases"]]
            assert all(
                p.status == "withheld"
                and not p.report.cause
                and not p.options
                and p.report.usage.model_calls == 0
                for p in reports
            )
            result = dict(
                sha256=hashlib.sha256(data).hexdigest(), **preview["raw"], withheld=len(reports)
            )
            if name == "BGL":
                result.update(development=score(lines[:1000]), held_out=score(lines[1000:]))
            results[name] = result
    return results


if __name__ == "__main__":
    print(json.dumps(evaluate(Path("outputs/loghub")), indent=2))
