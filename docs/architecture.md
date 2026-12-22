# Investigation architecture

The workflow receives a signal identifying one service, one run and an observation time. It reads evidence from a local connector. Findings are checked against available observations before rendering reports.

```mermaid
flowchart TD
    S[Signal] --> T[Read run and triage]
    T --> D{More evidence needed and budget available?}
    D -->|Yes| P[Local or Gemini planner]
    P --> R[Allowlisted read]
    R --> M[Mask and validate time]
    M --> D
    D -->|No| V[Check SQL, limits or HTTP observations]
    V --> F[Finding or explicit uncertainty]
    F --> L[Attach advisory runbooks]
    L --> O[Reports and replay]
```

## Code map

All module paths below are relative to [src/incident_agent](../src/incident_agent).

| Module | Responsibility |
| --- | --- |
| [app/cli.py](../src/incident_agent/app/cli.py) | Demo, snapshot investigation and dashboard commands |
| [app/simulator.py](../src/incident_agent/app/simulator.py) | Builds a private SQLite example and captures real query results |
| [connectors](../src/incident_agent/connectors) | Reads completed SQLite observations or numbered JSON snapshots |
| [core/models.py](../src/incident_agent/core/models.py) | Signal, request, evidence, hypothesis, usage and diagnosis contracts |
| [graph/build.py](../src/incident_agent/graph/build.py) | LangGraph state, triage, tool scheduling, budget checks and termination |
| [core/llm.py](../src/incident_agent/core/llm.py) | Gemini prompts, JSON response schemas and usage accounting |
| [core/verify.py](../src/incident_agent/core/verify.py) | SQLGlot projection and schema comparison |
| [core/rules.py](../src/incident_agent/core/rules.py) | Compares measurements against effective policy and previous limits |
| [core/events.py](../src/incident_agent/core/events.py) | Normalizes HTTP events and checks request correlation |
| [retrieval/history.py](../src/incident_agent/retrieval/history.py) | Scores curated synthetic runbook examples using BM25 |
| [core/store.py](../src/incident_agent/core/store.py) | Persists the evidence ledger, report and trace |
| [reporting](../src/incident_agent/reporting) | Markdown output and offline HTML replay |

## Input contracts

Use a two-to-six-digit filename under [scenarios](../scenarios), such as `21.json`. Use synthetic inputs only. The file must include a signal with `service`, `run_id` and a timezone-aware `observed_at`. Use either a records object or an events array.

### Measurement example

Save the following as `scenarios/21.json` in a local working copy.

```json
{
  "signal": {"service": "sorter", "run_id": "sample-21", "observed_at": "2026-12-21T10:05:00Z"},
  "records": {
    "contract": {"ts": "2026-12-21T10:01:00Z", "data": {"metric": "late_fraction", "operator": "max", "limit": 0.02}},
    "metrics": {"ts": "2026-12-21T10:03:00Z", "data": {"metric": "late_fraction", "value": 0.08}},
    "run": {"ts": "2026-12-21T10:04:00Z", "data": {"state": "success", "metric": "late_fraction", "value": 0.08}}
  }
}
```

Run `uv run incident-agent investigate 21 --output outputs/21`. The job succeeded but 8% exceeds the 2% maximum. Change only the metrics value to 0.01 and run again in a different output folder. The two observations now conflict, so the investigator should withhold the diagnosis.

Supported control sources are `contract`, `config`, `quota`, `policy` and `capacity`. Each control must have the same metric name and a numeric minimum or maximum set before the measurement. Use `min` or `max` as the operator. History provides an earlier measurement and limit. Dependency edges point from provider to consumer.

### SQL example

[Case 09](../scenarios/09.json) supplies run, query, previous and current schema, earlier successful SQL and dependencies. A query change and an unchanged table can explain a missing-column failure. Where the SQL is identical, compare the projected fields across the old and new schemas. Both paths require a matching runtime error. The verifier parses simple projections and never runs SQL retrieved from evidence.

### HTTP example

[Case 10](../scenarios/10.json) uses request, gateway, route, topology and baseline events. Each event has a timestamp and service. Matching requires trace, target and status agreement. A successful baseline followed by a route change provides context for the failure. It does not establish why the endpoint returned an error. Supply only one observation of each type for the service. Optional `before` edges allow topology comparison in the dashboard.

## Boundaries and extension points

The simulator finishes writing before the investigator opens the snapshot in read-only mode. Tool selection is limited to available source names. Scoring labels belong in [evals/expected](../evals/expected), outside the connector. Never put the expected answer in a source record.

To add a new source type, extend the request contract, implement a read-only connector, define independent verification and missing-evidence behavior, and add positive and contradictory tests. The current CLI expects the repository layout and does not connect to a production monitoring system.
