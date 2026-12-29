import json

import pytest

from incident_agent.connectors.rawlogs import read_line, scan
from incident_agent.connectors.uploads import Invalid, ingest
from incident_agent.review.workflow import review


def test_label_is_not_a_feature():
    line = " 1117838570 date node clock node RAS KERNEL FATAL data TLB error"
    assert read_line("-" + line) == read_line("ALERT" + line)
    assert read_line("-" + line)[-1]
    assert not read_line("ALERT" + line.replace("FATAL", "INFO"))[-1]


@pytest.mark.parametrize(
    "line,expected",
    [
        ("17/06/09 20:10:40 ERROR my.executor: exception", "Spark"),
        ("081109 203615 148 ERROR dfs.node: failure", "HDFS"),
        ("svc.log 2017-05-16 00:00:00.008 25746 INFO nova.wsgi [req] status: 503", "OpenStack"),
        ("- 1117838570 date node clock node RAS KERNEL FATAL data storage interrupt", "BGL"),
    ],
)
def test_raw_alert(tmp_path, line, expected):
    text = line + " secret_input\n" + line + "\nbroken"
    result = ingest(json.dumps(dict(format="log", text=text, save=True)), tmp_path)
    assert result["raw"] == dict(format=expected, parsed=2, unparsed=1, alerts=2)
    (key,) = result["cases"]
    pkg = review(key, tmp_path)
    assert pkg.status == "withheld" and pkg.report.incident.status == "inconclusive"
    assert pkg.report.timeline[0].record["sample_lines"] == [1, 2]
    assert "secret_input" not in pkg.model_dump_json()
    assert pkg.report.usage.model_calls == 0


def test_reject_mixed_and_oversize():
    line = "17/06/09 20:10:40 INFO executor: normal\n"
    with pytest.raises(ValueError):
        scan(line + "081109 203615 148 INFO dfs.node: normal")
    with pytest.raises(Invalid):
        ingest(json.dumps(dict(format="log", text=line * 2001)), None)
