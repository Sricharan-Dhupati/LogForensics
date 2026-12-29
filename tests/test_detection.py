import json

import pytest

from incident_agent.connectors.rawlogs import scan
from incident_agent.connectors.uploads import Invalid, ingest


def event(msg, second=0, level="INFO", host="host1"):
    return f"- {1117838570 + second} date {host} clock node RAS KERNEL {level} {msg}"


def test_context_and_labels():
    lines = [
        event(s, level="FATAL")
        for s in [
            "error loading /private: invalid or missing program image",
            "exception syndrome register: 42",
            "total of 2 errors detected and corrected",
            "kernel terminated for reason 22",
            "no alerts are active",
            "panic after recovered successfully",
        ]
    ]
    text = "\n".join(lines)
    result = scan(text, include_flags=True)
    assert result["flags"] == {4, 6}
    assert scan(text.replace("- ", "TAG "), include_flags=True)["flags"] == result["flags"]
    assert sum(result["detection"]["suppressed"].values()) == 4
    assert "private" not in str(result) and "host1" not in str(result)


def test_frequency_does_not_promote_weak_signal():
    text = "\n".join(event(f"read timeout port {n}") for n in range(20))
    assert scan(text)["alerts"] == 0
    assert scan(text.replace("INFO", "ERROR"))["detection"]["groups"] == 1


def test_temporal_correlation_and_isolation():
    text = event("timeout", 30) + "\n" + event("connection refused")
    assert scan(text, window=30, include_flags=True)["flags"] == {1}
    assert scan(text, window=29)["alerts"] == 0
    assert scan(text.replace("host1", "host2", 1))["alerts"] == 0
    assert scan(event("timeout"))["alerts"] == 0


def test_template_window_and_score():
    text = "\n".join(event(f"failed on port {n}", n, "ERROR") for n in (0, 2, 4, 40))
    result = scan(text, window=3)
    assert result["alerts"] == 4 and len(result["results"]) == 2
    top = result["detection"]["leaders"][0]
    assert top["count"] == 3 and top["score"] == sum(top["factors"].values())
    assert scan(text, window=60)["detection"]["groups"] == 1


def test_explicit_limit():
    text = "\n".join(event("panic", n * 200) for n in range(102))
    result = scan(text)
    assert len(result["results"]) == 100
    assert result["detection"]["omitted"] == 2
    assert result["alerts"] == 102


@pytest.mark.parametrize("window", [True, 0, 3601, 1.5, "123"])
def test_invalid_window(window):
    with pytest.raises(Invalid):
        ingest(json.dumps(dict(text=event("panic"), format="log", window=window)), None)


def test_additional_formats():
    thunder = "- 1131566461 2005.11.09 dn228 Nov 9 12:01:01 node kernel: panic"
    assert scan(thunder)["alerts"] == 1
    assert scan("[Sun Dec 04 04:47:44 2005] [error] failed")["alerts"] == 1
