"""Offline paired replay. Run from repository root with Milestone 9 in git history."""

import hashlib
import importlib.util
import json
import subprocess
import tempfile
from collections import Counter
from pathlib import Path
from time import perf_counter
from unittest.mock import patch

from evals.reserve import FIRST, ROOT, STARTS
from incident_agent.connectors import rawlogs
from incident_agent.connectors.uploads import ingest
from incident_agent.review.workflow import review


def baseline(folder):
    path = Path(folder) / "baseline.py"
    path.write_bytes(
        subprocess.check_output(["git", "show", "e3a8f1d:src/incident_agent/connectors/rawlogs.py"])
    )
    spec = importlib.util.spec_from_file_location("baseline", path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def replay(paths, old=None, labeled=True):
    total = Counter()
    digest = hashlib.sha256()
    elapsed = 0
    for path in paths:
        data = path.read_bytes()
        digest.update(data)
        lines = data.decode().splitlines()
        assert len(lines) == 2000
        if labeled:
            truth = {i for i, line in enumerate(lines, 1) if not line.startswith("- ")}
            lines = ["- " + line.split(" ", 1)[1] for line in lines]
        text = "\n".join(lines)

        def adapter(text, *, window):
            result = old.scan(text)
            if result:
                result["detection"] = {"groups": len(result["results"]), "omitted": 0}
            return result

        if old:
            if not old.scan(text):
                return {"supported": False}
            flags = {
                i
                for i, line in enumerate(lines, 1)
                if (parsed := old.read_line(line)) and parsed[-1]
            }
        else:
            flags = rawlogs.scan(text, include_flags=True)["flags"]
        with (
            tempfile.TemporaryDirectory() as folder,
            patch.object(rawlogs, "scan", adapter if old else rawlogs.scan),
        ):
            body = json.dumps(dict(text=text, format="log", save=True))
            start = perf_counter()
            result = ingest(body, folder)
            elapsed += perf_counter() - start
            assert result["raw"]["alerts"] == len(flags)
            for key in result["cases"]:
                pkg = review(key, folder)
                assert (
                    pkg.status == "withheld"
                    and not pkg.report.cause
                    and not pkg.options
                    and pkg.report.usage.model_calls == 0
                )
            total.update(
                lines=len(lines),
                parsed=result["raw"]["parsed"],
                alerts=len(flags),
                groups=result["detection"]["groups"],
                withheld=len(result["cases"]),
                omitted=result["detection"]["omitted"],
            )
        if labeled:
            total.update(
                tp=len(truth & flags),
                fp=len(flags - truth),
                fn=len(truth - flags),
                tn=len(lines) - len(truth | flags),
            )
    output = dict(
        total, sha256=digest.hexdigest(), mean_ingest_ms=round(1000 * elapsed / len(paths), 2)
    )
    if labeled:
        tp, fp, fn = total["tp"], total["fp"], total["fn"]

        def ratio(a, b):
            return round(a / b, 5) if b else None

        output.update(
            precision=ratio(tp, tp + fp),
            recall=ratio(tp, tp + fn),
            f1=ratio(2 * tp, 2 * tp + fp + fn),
        )
    return output


if __name__ == "__main__":
    with tempfile.TemporaryDirectory() as folder:
        old = baseline(folder)
        reports = {}
        for name, paths in {
            "BGL": [ROOT / f"window{i}.log" for i in STARTS],
            "BGL_discovery": [ROOT / f"window{i}.log" for i in FIRST],
            "Thunderbird": [ROOT / "thunder.log"],
            "Apache": [ROOT / "apache.log"],
            "BGL_old": [ROOT / "loghub/BGL.log"],
        }.items():
            reports[name] = {
                version: replay(paths, module, name != "Apache")
                for version, module in [("M9", old), ("M10A", None)]
            }
            print(name, reports[name], flush=True)
        Path("docs/compare10.json").write_text(json.dumps(reports, indent=2) + "\n")
