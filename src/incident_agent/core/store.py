import hashlib
import json
import sqlite3
from contextlib import closing

from incident_agent.reporting.render import markdown


def save(report, output):
    output.mkdir(parents=True, exist_ok=True)
    with closing(sqlite3.connect(output / "evidence.sqlite")) as db, db:
        db.execute(
            "CREATE TABLE IF NOT EXISTS evidence (run TEXT,id TEXT,source TEXT,ts TEXT,payload TEXT,sha256 TEXT,PRIMARY KEY(run,id))"
        )
        db.execute("DELETE FROM evidence WHERE run=?", (report.signal.run_id,))
        for item in report.timeline:
            payload = json.dumps(item.record, sort_keys=True)
            db.execute(
                "INSERT INTO evidence VALUES(?,?,?,?,?,?)",
                (
                    report.signal.run_id,
                    item.id,
                    item.source,
                    item.timestamp.isoformat(),
                    payload,
                    hashlib.sha256(payload.encode()).hexdigest(),
                ),
            )
    with (output / "trace.jsonl").open("w", encoding="utf-8") as trace:
        for step, event in enumerate(report.trace, 1):
            print(
                json.dumps({"step": step, "event": event, "run": report.signal.run_id}), file=trace
            )
    (output / "report.json").write_text(report.model_dump_json(indent=2), encoding="utf-8")
    summary = markdown(report)
    (output / "report.md").write_text(summary, encoding="utf-8")
    return summary
