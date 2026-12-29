"""Read common Loghub line formats without retaining free text or host identifiers."""

import hashlib
import json
import re
from collections import defaultdict
from datetime import datetime, timezone

from incident_agent.connectors.fixtures import Fixture

LEVEL = (
    r"(INFO|NOTICE|TRACE|DEBUG|WARN(?:ING)?|ERROR|FATAL|SEVERE|CRITICAL|ALERT|EMERGENCY|FAILURE)"
)
FORMATS = {
    "BGL": (re.compile(r"\S+ (\d{10}) \S+ \S+ \S+ \S+ \S+ (\S+) " + LEVEL + r"\s+(.*)"), None),
    "HDFS": (re.compile(r"(\d{6} \d{6}) \d+ " + LEVEL + r" ([\w.$-]+):\s*(.*)"), "%y%m%d %H%M%S"),
    "Spark": (
        re.compile(r"(\d\d/\d\d/\d\d \d\d:\d\d:\d\d) " + LEVEL + r" ([\w.$-]+):\s*(.*)"),
        "%y/%m/%d %H:%M:%S",
    ),
    "OpenStack": (
        re.compile(
            r"\S+ (\d{4}-\d\d-\d\d \d\d:\d\d:\d\d[.,]\d+) \d+ " + LEVEL + r" ([\w.$-]+)\s+(.*)"
        ),
        "%Y-%m-%d %H:%M:%S.%f",
    ),
}
FAULT = re.compile(
    r"\b(error|failed|failure|fatal|panic|timeout|exception|denied|out of memory|data storage interrupt)\b",
    re.I,
)


def read_line(line):
    for name, (pattern, fmt) in FORMATS.items():
        match = pattern.fullmatch(line.strip())
        if not match:
            continue
        stamp, level, component, message = match.groups()
        if name == "BGL":
            component, level = level, component
        try:
            time = (
                datetime.strptime(stamp.replace(",", "."), fmt).replace(tzinfo=timezone.utc)
                if fmt
                else datetime.fromtimestamp(int(stamp), timezone.utc)
            )
        except (ValueError, OSError, OverflowError):
            return None
        code = re.search(r"\bstatus:\s*([45]\d\d)\b", message) if name == "OpenStack" else None
        alert = level in {"ERROR", "FATAL", "SEVERE", "CRITICAL", "ALERT", "EMERGENCY", "FAILURE"}
        reason = None
        if code:
            reason = "HTTP " + code[1]
        elif alert and (name != "BGL" or FAULT.search(message)):
            reason = "fault signal"
        if not re.fullmatch(r"[\w.$-]{1,96}", component) or re.search(
            r"\d{10}|AIza|secret|password|token", component, re.I
        ):
            component = "unknown"
        return name, time, component, level, reason
    return None


def scan(text):
    lines = text.splitlines()
    if len(lines) > 2000:
        raise ValueError("Too many lines")
    groups = defaultdict(list)
    counts = defaultdict(int)
    for idx, line in enumerate(lines, 1):
        parsed = read_line(line)
        if parsed:
            name, time, component, level, reason = parsed
            counts[name] += 1
            if reason:
                groups[name, component, level, reason].append((time, idx))
    if not counts:
        return None
    if len(counts) != 1 or len(groups) > 100:
        raise ValueError("Split the log by format or component")
    name = next(iter(counts))
    digest = hashlib.sha256(text.encode()).hexdigest()
    results = {}
    for (_, component, level, reason), items in groups.items():
        ts = max(items)[0].isoformat()
        data = dict(
            state="alert",
            input_sha256=digest,
            format=name,
            level=level,
            signal=reason,
            count=len(items),
            first_seen=min(items)[0].isoformat(),
            sample_lines=[n for _, n in items[:10]],
            clock="epoch" if name == "BGL" else "UTC assumed",
        )
        snapshot = dict(
            signal=dict(run_id=f"{name}-line-{items[0][1]}", service=component, observed_at=ts),
            records=dict(run=dict(ts=ts, data=data)),
        )
        Fixture(snapshot)
        payload = json.dumps(snapshot, sort_keys=True)
        results["u" + hashlib.sha256(payload.encode()).hexdigest()[:20]] = payload
    return dict(
        format=name,
        parsed=counts[name],
        unparsed=len(lines) - counts[name],
        alerts=sum(map(len, groups.values())),
        results=results,
    )
