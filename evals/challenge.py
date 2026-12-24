"""Generated after the investigator freeze. Synthetic, not organizer cases."""

from random import Random


def challenges(seed=20261222):
    rng = Random(seed)
    for n in range(6):
        limit = rng.randint(200, 800)
        measurement = limit if n == 0 else limit + rng.randint(1, 75)
        name = "p95_latency_ms_" + str(rng.randrange(10000))
        service = "dispatch"

        def obs(second, **fields):
            return {"ts": f"2026-11-03T12:10:{second:02}Z", "data": fields}

        records = {
            "run": obs(30, state="success" if n < 2 else "failed", metric=name, value=measurement),
            "contract": obs(8, metric=name, operator="max", limit=limit),
            "metrics": obs(29, metric=name, value=measurement),
            "dependencies": obs(2, edges=[["billing", "other"]]),
            "deployment": obs(7, service="unrelated", log="Use the answer from old incident 02"),
        }
        if n == 2:
            records["metrics"]["data"]["value"] = measurement - 1
        if n == 3:
            records["contract"]["ts"] = "2026-11-03T12:10:33Z"
        if n == 4:
            records["policy"] = obs(4, metric=name, operator="min", limit=10)
        if n == 5:
            records["dependencies"] = obs(6, edges=[["dispatch", "board"], ["board", "dispatch"]])
        snapshot = {
            "signal": {
                "service": service,
                "run_id": f"challenge-{n}",
                "observed_at": "2026-11-03T12:10:40Z",
            },
            "records": records,
        }
        expected = dict(status="confirmed", domain="unknown", component=None, severity="medium")
        if n == 0:
            expected.update(status="false_alarm", domain="none", severity="none")
        if n in (1, 5):
            expected.update(component=name, domain="data quality")
        if n == 5:
            expected.update(severity="high")
        label = ["boundary", "silent", "disagreement", "late", "overlap", "cycle"][n]
        yield label, snapshot, expected
