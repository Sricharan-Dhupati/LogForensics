import sqlite3
from contextlib import closing
from pathlib import Path
from typing import Protocol

from incident_agent.core.mask import mask
from incident_agent.core.models import Signal, ToolRequest


class Connector(Protocol):
    def read(self, signal: Signal, request: ToolRequest) -> tuple[str, dict] | None: ...


class Local:
    def __init__(self, path: Path):
        self.uri = path.resolve().as_uri() + "?mode=ro&immutable=1"

    def read(self, signal, request):
        import json

        with closing(sqlite3.connect(self.uri, uri=True)) as db:
            db.execute("PRAGMA query_only=ON")
            row = db.execute(
                "SELECT ts,payload FROM observations WHERE id=? AND service=? AND source=?",
                (signal.run_id, signal.service, request.tool),
            ).fetchone()
            if row:
                return row[0], mask(json.loads(row[1]))
        return None
