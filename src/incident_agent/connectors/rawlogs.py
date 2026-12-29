"""Read common Loghub line formats without retaining free text or host identifiers."""

import hashlib
import json
import re
from datetime import datetime, timezone

from incident_agent.connectors.detection import Event, detect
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

FORMATS.update(
    {
        "Thunderbird": (
            re.compile(
                r"\S+ (\d{10}) \S+ \S+ \w{3}\s+\d+ \d\d:\d\d:\d\d \S+\s+([^\s:\[]+)(?:\[\d+\])?:?\s*(.*)"
            ),
            None,
        ),
        "Apache": (re.compile(r"\[([^\]]+)\] \[(\w+)\] (.*)"), "%a %b %d %H:%M:%S %Y"),
    }
)


def parse_event(line):
    for name, (pattern, fmt) in FORMATS.items():
        match = pattern.fullmatch(line.strip())
        if not match:
            continue
        if name == "Thunderbird":
            stamp, component, message = match.groups()
            component = component.partition("(")[0]
            level = "UNKNOWN"
        elif name == "Apache":
            stamp, level, message = match.groups()
            level = level.upper()
            component = "apache"
        else:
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
        if not re.fullmatch(r"[\w.$-]{1,96}", component) or re.search(
            r"\d{10}|AIza|secret|password|token", component, re.I
        ):
            component = "unknown"

        host = line.split(None, 4)[3] if not fmt else ""
        return Event(name, time, component, level, message, host)


def read_line(line):
    event = parse_event(line)
    if event:
        _, groups, _ = detect([(1, event)])
        return (
            event.name,
            event.time,
            event.component,
            event.level,
            groups[0][0][2] if groups else None,
        )


def scan(text, *, window=120, include_flags=False):
    lines = text.splitlines()
    if len(lines) > 2000:
        raise ValueError("Too many lines")
    events = [(i, event) for i, line in enumerate(lines, 1) if (event := parse_event(line))]
    if not events:
        return None
    names = {event.name for _, event in events}
    if len(names) != 1:
        raise ValueError("Split the log by format")
    name = names.pop()
    flags, groups, details = detect(events, window)
    digest = hashlib.sha256(text.encode()).hexdigest()
    results = {}
    for (component, level, reason, template), group in groups[:100]:
        ts = group["last"].isoformat()
        items = group["lines"]
        data = dict(
            state="alert",
            input_sha256=digest,
            format=name,
            level=level,
            signal=reason,
            count=len(items),
            first_seen=group["first"].isoformat(),
            sample_lines=items[:10],
            clock="epoch" if name in {"BGL", "Thunderbird"} else "UTC assumed",
            template=template,
            score=group["score"],
            factors=group["factors"],
            window_seconds=window,
        )
        snapshot = dict(
            signal=dict(run_id=f"{name}-line-{items[0]}", service=component, observed_at=ts),
            records=dict(run=dict(ts=ts, data=data)),
        )
        Fixture(snapshot)
        payload = json.dumps(snapshot, sort_keys=True)
        results["u" + hashlib.sha256(payload.encode()).hexdigest()[:20]] = payload

    details["leaders"] = [
        dict(
            component=k[0],
            reason=k[2],
            template=k[3],
            count=len(g["lines"]),
            score=g["score"],
            factors=g["factors"],
            line=g["lines"][0],
        )
        for k, g in groups[:3]
    ]
    result = dict(
        format=name,
        parsed=len(events),
        unparsed=len(lines) - len(events),
        alerts=len(flags),
        results=results,
        detection=details,
    )
    if include_flags:
        result["flags"] = flags
    return result
