from datetime import datetime
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field

Tool = Literal[
    "run",
    "history",
    "query",
    "schema",
    "previous",
    "dependencies",
    "metrics",
    "policy",
    "config",
    "quota",
    "capacity",
    "contract",
    "deployment",
]


class Contract(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)


class Signal(Contract):
    run_id: str
    service: str
    observed_at: datetime


class Evidence(Contract):
    id: str
    source: Tool
    timestamp: datetime
    record: dict


class Hypothesis(Contract):
    explanation: str
    assessment: Literal["supported", "weakened", "open"]
    citations: list[str]


class ToolRequest(Contract):
    tool: Tool


class UsageMetrics(BaseModel):
    calls: int = 0
    iterations: int = 0
    model_calls: int = 0
    tokens: int | None = 0


class Incident(Contract):
    status: Literal["confirmed", "false_alarm", "inconclusive"]
    severity: Literal["high", "medium", "none", "unknown"]
    domain: str


class Diagnosis(Contract):
    signal: Signal
    incident: Incident
    backend: str
    model: str
    confidence: Literal["high", "medium", "low"]
    cause: str | None
    chain: list[str]
    hypotheses: list[Hypothesis]
    checks: dict
    missing: list[str]
    timeline: list[Evidence]
    affected: list[str]
    trace: list[str]
    usage: UsageMetrics
    citations: list[str] = Field(default_factory=list)
