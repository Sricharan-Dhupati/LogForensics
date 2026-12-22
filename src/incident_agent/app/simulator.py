"""Producer only. Creates a fresh disposable platform snapshot before investigation."""

import json
import sqlite3
from contextlib import closing
from datetime import datetime, timedelta, timezone
from pathlib import Path

from incident_agent.core.models import Signal


def simulate(path: Path, healthy=False) -> Signal:
    path.touch(exist_ok=False)
    service = "shipment_transform"
    run_id = "run-002"
    query = "SELECT shipment_id, delivery_status FROM shipments"
    with closing(sqlite3.connect(path)) as db:
        tick = datetime.now(timezone.utc) - timedelta(seconds=10)

        def record(source, **data):
            nonlocal tick
            tick += timedelta(seconds=1)
            ts = tick.isoformat()
            db.execute(
                "INSERT INTO observations VALUES(?,?,?,?,?)",
                (run_id, service, source, ts, json.dumps(data)),
            )

        def snapshot(source):
            record(
                source,
                table="shipments",
                columns=[r[1] for r in db.execute("PRAGMA table_info(shipments)")],
            )

        db.execute("CREATE TABLE observations(id,service,source,ts,payload)")
        db.execute("CREATE TABLE shipments(shipment_id INTEGER,delivery_status TEXT)")
        db.execute("INSERT INTO shipments VALUES(1,'delivered')")
        record("dependencies", edges=[["shipments", service], [service, "delivery_dashboard"]])
        snapshot("previous")
        record("history", rows=len(db.execute(query).fetchall()), sql=query)
        if not healthy:
            db.execute("ALTER TABLE shipments RENAME COLUMN delivery_status TO status")
        snapshot("schema")
        record("query", sql=query)
        try:
            rows = db.execute(query).fetchall()
            record("run", state="success", rows=len(rows))
        except sqlite3.OperationalError as exc:
            record("run", state="failed", error=str(exc))
        db.commit()
    return Signal(run_id=run_id, service=service, observed_at=datetime.now(timezone.utc))
