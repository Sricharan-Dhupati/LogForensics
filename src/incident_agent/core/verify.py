import re

import sqlglot
from sqlglot import exp
from sqlglot.errors import SqlglotError


def compare(evidence):
    """Static check only. Never execute SQL from telemetry."""
    required = {"previous", "schema", "history", "query", "run"}
    if not required.issubset(evidence):
        return {}
    old, new, history, query, run = [
        evidence[k] for k in ("previous", "schema", "history", "query", "run")
    ]
    sql = query.record.get("sql")
    if not isinstance(sql, str) or len(sql) > 4096:
        return {}
    try:
        statements = sqlglot.parse(sql, read="sqlite")
    except SqlglotError:
        return {}
    if len(statements) != 1 or not isinstance(statements[0], exp.Select):
        return {}
    ast = statements[0]
    tables = list(ast.find_all(exp.Table))
    if len(tables) != 1 or any(not isinstance(x, exp.Column) for x in ast.expressions):
        return {}
    table = tables[0].name
    if not table == old.record.get("table") == new.record.get("table"):
        return {}
    for snapshot in (old, new):
        fields = snapshot.record.get("columns")
        if not isinstance(fields, list) or not all(isinstance(field, str) for field in fields):
            return {}
    if not isinstance(history.record.get("rows"), int) or history.record["rows"] < 0:
        return {}
    columns = {c.name.lower() for c in ast.find_all(exp.Column)}

    def absent(snapshot):
        return sorted(columns - {s.lower() for s in snapshot.record["columns"]})

    before, after = absent(old), absent(new)
    match = re.fullmatch(r"no such column: ([a-zA-Z_]\w*)", run.record.get("error", ""), re.I)
    return {
        "table": table,
        "missing_before": before,
        "missing_now": after,
        "unchanged_sql": history.record.get("sql") == sql,
        "ordered": old.timestamp
        <= history.timestamp
        <= new.timestamp
        <= query.timestamp
        <= run.timestamp,
        "matches_error": bool(match and match[1].lower() in after),
    }
