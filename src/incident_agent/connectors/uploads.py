"""Local structured event ingestion. Retain only supported evidence fields."""

import csv
import hashlib
import io
import json
import math
import re
import shlex
from collections import defaultdict
from itertools import islice
from pathlib import Path

from pydantic import AwareDatetime, TypeAdapter

from incident_agent.connectors.fixtures import Fixture
from incident_agent.core.mask import mask
from incident_agent.core.rules import DOMAINS, breached

ALIASES = {
    "ts": "timestamp time datetime @timestamp",
    "service": "app service_name job",
    "run_id": "job_id execution_id request_id",
    "type": "kind event event_type source",
    "state": "result outcome level",
    "status": "http_status status_code",
    "trace": "trace_id",
    "target": "endpoint host",
    "value": "observed measurement",
    "limit": "threshold",
    "metric": "metric_name",
    "operator": "op",
    "upstream": "producer",
    "downstream": "consumer",
    "before": "old_target",
    "after": "new_target",
}
TIME = TypeAdapter(AwareDatetime)
TYPES = {
    "request": "run",
    "measurement": "metrics",
    "route": "deployment",
    "baseline": "history",
    "edge": "dependencies",
}


class Invalid(ValueError):
    pass


def unique(pairs):
    row = {}
    for key, value in pairs:
        if key in row:
            raise Invalid("Duplicate field in record.")
        row[key] = value
    return row


def parse(text, fmt):
    if fmt == "csv":
        reader = csv.DictReader(io.StringIO(text), strict=True)
        if (
            not reader.fieldnames
            or len(reader.fieldnames) > 80
            or len(set(reader.fieldnames)) != len(reader.fieldnames)
        ):
            raise Invalid("CSV needs unique column names.")
        return list(islice(reader, 2001))
    if fmt == "json":
        data = json.loads(text, object_pairs_hook=unique)
        if isinstance(data, dict):
            return data.get("events", [data])
        return data
    if fmt == "jsonl":
        return [
            json.loads(line, object_pairs_hook=unique) for line in text.splitlines() if line.strip()
        ]
    if fmt == "log":
        return [
            unique(part.split("=", 1) for part in shlex.split(line))
            for line in text.splitlines()
            if line.strip()
        ]
    raise Invalid("Choose JSON, JSONL, CSV or key=value logs.")


def fields(rows, overrides):
    if (
        not isinstance(rows, list)
        or not 1 <= len(rows) <= 2000
        or any(not isinstance(r, dict) or None in r for r in rows)
    ):
        raise Invalid("Supply 1–2000 event objects with matching columns.")
    keys = sorted(set().union(*(r.keys() for r in rows)))
    if len(keys) > 80 or any(not k or len(k) > 80 for k in keys):
        raise Invalid("Use up to 80 named columns.")
    if not isinstance(overrides, dict) or set(overrides) - ALIASES.keys():
        raise Invalid("Unknown mapping.")
    mapping = {}
    for name, aliases in ALIASES.items():
        options = [k for k in keys if k.lower() in [name, *aliases.split()]]
        if name in overrides:
            options = [overrides[name]]
        if len(options) > 1 or (options and options[0] not in keys):
            raise Invalid(f"Select one column for {name}.")
        if options:
            mapping[name] = options[0]
    if len(set(mapping.values())) != len(mapping):
        raise Invalid("Map each column only once.")
    return mapping


def event(row, mapping):
    data = {}
    for key, col in mapping.items():
        v = row.get(col)
        if v is None or v == "":
            continue
        if key in ("value", "limit", "status") and not (key == "status" and str(v).isalpha()):
            if isinstance(v, bool):
                raise ValueError
            v = float(v)
            if not math.isfinite(v):
                raise ValueError
            if key == "status":
                if not v.is_integer() or not 100 <= v <= 599:
                    raise ValueError
                v = int(v)
        else:
            if not isinstance(v, (str, int)) or not str(v).strip() or len(str(v)) > 128:
                raise ValueError
            v = str(v).strip()
            if mask(v) != v or not v.isprintable():
                raise Invalid("Use non-sensitive identifiers and values.")
        data[key] = v
    if isinstance(data.get("status"), str):
        data.setdefault("state", data.pop("status"))
    ts = TIME.validate_python(data.pop("ts"))
    service = data.pop("service")
    run = data.pop("run_id", data.get("trace"))
    if not run:
        raise KeyError
    kind = data.pop("type", "run").lower()
    kind = TYPES.get(kind, kind)
    if kind not in {*DOMAINS, "run", "gateway", "metrics", "history", "deployment", "dependencies"}:
        raise Invalid("Unsupported event type.")
    if kind == "run":
        state = data.get("state", "").lower()
        state = {
            "error": "failed",
            "failure": "failed",
            "fatal": "failed",
            "ok": "success",
            "succeeded": "success",
        }.get(state, state)
        if "status" in data:
            expected = "failed" if data["status"] >= 400 else "success"
            if state and state != expected:
                raise Invalid("Conflicting HTTP and run states.")
            state = expected
        if state not in ("failed", "success"):
            raise Invalid("Run needs a state or HTTP status.")
        data["state"] = state
    return (service, run), (ts, kind, data)


def normalize(rows, mapping):
    groups = defaultdict(list)
    for i, row in enumerate(rows, 1):
        try:
            key, item = event(row, mapping)
            groups[key].append(item)
        except Invalid as exc:
            raise Invalid(f"Record {i} · {exc}") from None
        except (KeyError, TypeError, ValueError, OverflowError):
            raise Invalid(
                f"Record {i} · Check timestamp with timezone, service, run ID and numeric fields."
            ) from None
    if len(groups) > 100:
        raise Invalid("Use at most 100 service/run groups.")
    results = {}
    skipped = late = 0
    for (service, run), items in groups.items():
        runs = [item for item in items if item[1] == "run"]
        if not runs:
            skipped += 1
            continue
        if len(runs) != 1:
            raise Invalid("Use one run event per service and run ID.")
        cutoff, _, obs = runs[0]
        records = {}
        edges = []
        for ts, kind, data in items:
            if ts > cutoff:
                late += 1
                continue
            if kind == "dependencies":
                if not data.get("upstream") or not data.get("downstream") or len(edges) >= 500:
                    raise Invalid("Supply up to 500 upstream/downstream pairs per run.")
                edges.append([data["upstream"], data["downstream"]])
                if kind in records:
                    ts = max(ts, TIME.validate_python(records[kind]["ts"]))
                data = {"edges": edges}
            elif kind in records:
                raise Invalid("Ambiguous evidence. Use one observation per type per run.")
            records[kind] = {"ts": ts.isoformat(), "data": data}
        if obs["state"] == "success" and not any(
            name in DOMAINS
            and obs.get("metric")
            and r["data"].get("metric") == obs["metric"]
            and breached(obs.get("value"), r["data"])
            for name, r in records.items()
        ):
            skipped += 1
            continue
        snapshot = {
            "signal": {"run_id": run, "service": service, "observed_at": cutoff.isoformat()},
            "records": records,
        }
        Fixture(snapshot)
        payload = json.dumps(snapshot, sort_keys=True, allow_nan=False)
        case = "u" + hashlib.sha256(payload.encode()).hexdigest()[:20]
        results[case] = payload
    return results, skipped, late


def ingest(body, root):
    try:
        req = json.loads(body)
        text = req["text"].lstrip("\ufeff")
        if len(text.encode()) > 1048576:
            raise Invalid("File exceeds 1 MiB.")
        from incident_agent.connectors.rawlogs import scan

        window = req.get("window", 120)
        if type(window) is not int or not 1 <= window <= 3600:
            raise Invalid("Window must be 1 to 3600 seconds.")
        raw = (
            scan(text, window=window)
            if req["format"] == "log" and not re.match(r"\s*[^\s=]+=", text)
            else None
        )
        if raw:
            results = raw.pop("results")
            skipped = late = 0
            rows = text.splitlines()
            mapping = {}
        else:
            rows = parse(text, req["format"])
            mapping = fields(rows, req.get("mapping", {}))
            results, skipped, late = normalize(rows, mapping)
        labels = {}
        for case, payload in results.items():
            signal = json.loads(payload)["signal"]
            labels[case] = signal["service"] + " / " + signal["run_id"]
        if req.get("save") is True:
            folder = Path(root) / "uploads"
            folder.mkdir(parents=True, exist_ok=True)
            for case, payload in results.items():
                path = folder / (case + ".json")
                tmp = path.with_suffix(".tmp")
                tmp.write_text(payload, encoding="utf8")
                tmp.replace(path)
        return dict(
            detection=raw.pop("detection") if raw else None,
            raw=raw,
            mapping=mapping,
            cases=labels,
            rows=len(rows),
            skipped=skipped,
            late=late,
        )
    except Invalid:
        raise
    except (
        AttributeError,
        ValueError,
        KeyError,
        TypeError,
        RecursionError,
        csv.Error,
        OverflowError,
    ):
        raise Invalid("Invalid file. Check the format and field mapping.") from None


def uploads(root):
    return sorted(
        p.stem
        for p in (Path(root) / "uploads").glob("u*.json")
        if re.fullmatch("u[a-f0-9]{20}", p.stem)
    )


def load_upload(root, case):
    raw = (Path(root) / "uploads" / (case + ".json")).read_bytes()
    if "u" + hashlib.sha256(raw).hexdigest()[:20] != case:
        raise Invalid("Saved input changed.")
    snapshot = json.loads(raw)
    source = Fixture(snapshot)
    source.http = "status" in snapshot["records"]["run"]["data"]
    return source
