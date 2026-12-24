import json
import re
from pathlib import Path

from pydantic import AwareDatetime

from incident_agent.core.mask import mask
from incident_agent.core.models import Contract, Signal, Tool


class Observation(Contract):
    ts: AwareDatetime
    data: dict


class Snapshot(Contract):
    signal: Signal
    records: dict[Tool, Observation]


class Fixture:
    def __init__(self, data):
        from incident_agent.core.events import normalize

        self.http = "events" in data
        snapshot = Snapshot.model_validate(normalize(data) if self.http else data)
        self.signal = snapshot.signal
        self._records = snapshot.records
        self.sources = ["run", *[name for name in snapshot.records if name != "run"]]

    @classmethod
    def load(cls, case):
        if not re.fullmatch(r"[0-9]{2,6}", case):
            raise ValueError("Expected a numeric scenario ID")
        root = Path("scenarios").resolve()
        path = (root / f"{case}.json").resolve()
        if path.parent != root or not path.is_file():
            raise ValueError("Scenario unavailable")
        try:
            return cls(json.loads(path.read_text(encoding="utf-8")))
        except (KeyError, TypeError, AttributeError) as exc:
            raise ValueError("Invalid snapshot") from exc

    def read(self, signal, request):
        row = self._records.get(request.tool)
        if signal == self.signal and row and row.ts <= signal.observed_at:
            return row.ts, mask(row.data)
