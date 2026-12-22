from incident_agent.core.models import Diagnosis


def markdown(d: Diagnosis):
    i = d.incident
    lines = [
        f"# LogForensics / {d.signal.service}",
        f"{i.status} | severity {i.severity} | {i.domain}",
        f"Planner: {d.backend} ({d.model})",
        f"Confidence: {d.confidence}",
        "## Diagnosis",
        d.cause or "No root cause asserted",
        "Evidence: " + ", ".join(d.citations),
        *d.chain,
        "Potential downstream impact: " + (", ".join(d.affected) or "none identified"),
        "## Hypotheses",
        *[f"- {h.explanation}: {h.assessment} [{', '.join(h.citations)}]" for h in d.hypotheses],
        "## Compatibility",
        str(d.checks),
        "## Missing information",
        *d.missing,
        "## Evidence timeline",
        *[f"- {e.timestamp.isoformat()} {e.id} {e.source} {e.record}" for e in d.timeline],
        "## Investigation trace",
        *d.trace,
        str(d.usage),
        "No operational changes applied.",
    ]
    return "\n\n".join(lines) + "\n"
