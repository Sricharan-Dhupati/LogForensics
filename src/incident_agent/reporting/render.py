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
        *[step for step in d.chain if step != d.cause],
        "Potential downstream impact: " + (", ".join(d.affected) or "none identified"),
        "## Hypotheses",
        *[
            f"- **{h.assessment}** {h.explanation} " + (", ".join(h.citations) or "(unverified)")
            for h in d.hypotheses
        ],
        "## Verification",
        *[f"- {k.replace('_', ' ')}: {v}" for k, v in d.checks.items()],
        "## Missing information",
        *d.missing,
        "## Historical leads (not evidence)",
        *d.leads,
        "## Evidence timeline",
        *[f"- {e.timestamp.isoformat()} {e.id} {e.source} {e.record}" for e in d.timeline],
        "## Investigation trace",
        *d.trace,
        str(d.usage),
        "No operational changes applied.",
    ]
    return "\n\n".join(lines) + "\n"
