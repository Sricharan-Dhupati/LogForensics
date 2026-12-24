"""Build an offline report viewer. Embed data as JSON, never as executable markup."""

import json
from pathlib import Path


def export(reports, path):
    data = json.dumps(
        {case: report.model_dump(mode="json") for case, report in reports.items()},
        ensure_ascii=True,
    ).replace("<", r"\u003c")
    template = Path(__file__).with_name("viewer.html").read_text(encoding="utf-8")
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(template.replace("__DATA__", data), encoding="utf-8")
