"""Per-upload detection. Templates and host keys never leave memory."""

import re
from collections import Counter, defaultdict, deque
from dataclasses import dataclass
from datetime import datetime

from drain3.drain import Drain

HIGH = {"ERROR", "FATAL", "SEVERE", "CRITICAL", "ALERT", "EMERGENCY", "FAILURE", "CRIT", "EMERG"}
FAULT = re.compile(
    r"\b(error|failed|failure|fatal|panic|timeout|timed out|exception|denied|out of memory|data storage interrupt|kernel terminated|exited abnormally|segfault|unrecoverable|connection refused|link has been severed)\b",
    re.I,
)
STRONG = re.compile(
    r"\b(panic|out of memory|kernel terminated|exited abnormally|segfault|unrecoverable|data storage interrupt)\b",
    re.I,
)
DIAGNOSTIC = re.compile(
    r"^(?:exception syndrome register|error status register|error address register)\b", re.I
)
RECOVERY = re.compile(
    r"\b(?:error corrected|detected and corrected|no alerts? (?:are )?active|no errors?|0 errors?|recovered successfully)\b",
    re.I,
)
INPUT = re.compile(
    r"error loading .{0,512}(?:invalid or missing program image|not a \w+ program image|no such file or directory)",
    re.I,
)
VARIABLE = re.compile(r"(?:\b0x[\da-f]+|\b\d+(?:\.\d+)*|/\S+)", re.I)
THRESHOLD = 60


@dataclass(frozen=True)
class Event:
    name: str
    time: datetime
    component: str
    level: str
    message: str
    host: str = ""

    def classify(self):
        msg = self.message
        if self.name == "OpenStack":
            code = re.search(r"\bstatus:\s*([45]\d\d)\b", msg)
            if code:
                return "HTTP " + code[1], 65
        if STRONG.search(msg):
            return "critical fault", 65
        if re.search(r"\.{3,}0\s*$", msg):
            return "inactive diagnostic bit", 0
        if INPUT.search(msg) or re.search(
            r"\bchdir\(.{0,512}\) failed: no such file or directory", msg, re.I
        ):
            return "missing application input", 0
        if DIAGNOSTIC.search(msg):
            return "diagnostic register", 0
        if RECOVERY.search(msg) and not re.search(
            r"\b(?:failed|failure|panic|fatal|timeout)\b", msg, re.I
        ):
            return "corrected or cleared", 0
        if FAULT.search(msg):
            return "fault signal", 45
        if self.level in HIGH:
            return ("severity alone", 0) if self.name == "BGL" else ("error severity", 45)
        return "routine", 0


def detect(events, window=120):
    if not 1 <= window <= 3600:
        raise ValueError("Window must be 1 to 3600 seconds")
    miner = Drain(max_clusters=512, sim_th=0.6)
    history = defaultdict(deque)
    frequencies = defaultdict(Counter)
    seen = set()
    suppressed = Counter()
    groups = {}
    flags = set()
    for idx, event in sorted(events, key=lambda pair: pair[1].time):
        reason, base = event.classify()
        if not base:
            if reason != "routine":
                suppressed[reason] += 1
            continue
        message = re.sub(
            r"(?i)\b(?:secret|password|token|authorization)\S*.*", "", event.message[:1024]
        ).strip()
        cluster, _ = miner.add_log_message(VARIABLE.sub("<*>", message) or reason)
        scope = (event.name, event.component, event.host)
        pattern = (cluster.cluster_id, reason)
        recent = history[scope]
        counts = frequencies[scope]
        while recent and (event.time - recent[0][0]).total_seconds() > window:
            _, expired = recent.popleft()
            counts[expired] -= 1
        repeat = counts[pattern]
        distinct = len(recent) > repeat
        # Repeating a weak signal alone must stay below threshold.
        factors = dict(
            signal=base,
            severity=15 if event.level in HIGH else 0,
            novelty=5 if (scope, pattern) not in seen else 0,
            frequency=min(15 if event.level in HIGH else 10, repeat * 5),
            correlation=15 if distinct else 0,
        )
        seen.add((scope, pattern))
        if base >= 45:
            recent.append((event.time, pattern))
            counts[pattern] += 1
        score = min(100, sum(factors.values()))
        if score < THRESHOLD:
            suppressed[reason + " below threshold"] += 1
            continue
        flags.add(idx)
        key = (event.component, event.level, reason, cluster.cluster_id)
        series = groups.setdefault(key, [])
        if not series or (event.time - series[-1]["last"]).total_seconds() > window:
            series.append(dict(first=event.time, last=event.time, lines=[], score=0))
        group = series[-1]
        group["last"] = event.time
        group["lines"].append(idx)
        if score > group["score"]:
            group.update(score=score, factors=factors)
    ranked = sorted(
        ((key, g) for key, series in groups.items() for g in series),
        key=lambda item: -item[1]["score"],
    )
    return (
        flags,
        ranked,
        dict(
            suppressed=suppressed,
            window=window,
            threshold=THRESHOLD,
            groups=len(ranked),
            omitted=max(0, len(ranked) - 100),
        ),
    )
