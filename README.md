# LogForensics

Milestone 2 investigates a local shipment pipeline and synthetic incident snapshots for the IITM FedEx SMART Center hackathon. Python 3.12 and uv are the tested setup.

## Run

```sh
uv sync --locked
uv run incident-agent demo
uv run incident-agent demo --healthy --output outputs/healthy
uv run pytest -q
uv run ruff check .
uv run ruff format --check .
```

The first run writes outputs/report.json and outputs/report.md. Choose another --output directory to retain previous results. The default mock planner uses local rules and needs no API key. The healthy control verifies the same run and closes a failed-execution alert as a false alarm. It does not assess data quality.

## Snapshot investigations

Run from the repository root. Add --live to ask Gemini to suggest tentative explanations and prioritize evidence. Use a different output directory for each run.

```sh
uv run incident-agent investigate 02 --output outputs/config
uv run incident-agent investigate 03 --output outputs/quality
uv run incident-agent investigate 07 --output outputs/contradiction
uv run incident-agent investigate 09 --output outputs/sql
uv run python -m evals.run
```

Cases 01–04 cover access, memory, data quality and request limits. Case 05 is a successful control. Cases 06 and 07 have missing or inconsistent observations. Case 08 tests queue capacity. Case 09 changes SQL while keeping the schema stable. The offline evaluator also runs both SQLite scenarios. Expected answers stay in evals/expected. Checks cover status, severity, domain, implicated field or metric, abstention and citation existence. These are authored regression cases, not independent hidden tests.

The connector reads scenarios/NN.json. Each file describes one service and run, an alert timestamp and per-source observations with ts and data. The investigation compares a run measurement with a second sample and an effective min/max rule. The source type determines the domain. A compliant successful run closes early. A breach with a previous passing baseline is tested against the old limit. The report describes the immediate violation. It does not establish why the measurement changed. Unsupported inputs may require normalization or a new verifier.

Evidence is saved to evidence.sqlite with payload hashes and run-scoped IDs. Trace events go to trace.jsonl. Reusing the same output directory replaces reports and reusing a run ID replaces that evidence. Trust only synthetic fixtures here. Do not submit real customer logs. The connector is read-only, but reports persist locally.

## Optional Gemini planner

Copy .env.example to .env, set GEMINI_API_KEY and set IA_MODEL to an accessible model supporting structured output. Never commit credentials. Run `uv run incident-agent demo --live`. The demo explicitly selects its backend via --live regardless of IA_LLM. The configured model name is a placeholder until verified with your account.

SQL planning sends tool names, failure category and comparison flags. Snapshot planning also sends selected metric names, states, numbers, operators and missing-check labels in src/incident_agent/core/llm.py. Temperature is zero, IA_SEED is optional. Gemini ranks the next reads. Local rules complete missing choices and verify the final diagnosis. A provider error or unusable plan is recorded as a fallback and produces exit code 2 after report generation. Unknown token usage is null. Each invocation records model, tool counts, iterations and token totals. See uv.lock for SDK versions.

## How it works

1. The producer in app/simulator.py creates a temporary SQLite database, runs a successful query, optionally renames a field, and records the next execution result. Events use a synthetic monotonically increasing clock. The producer closes before investigation.
2. A LangGraph workflow receives the run signal. The connector opens the completed database read-only and exposes six bounded metadata lookups. The investigator never executes retrieved SQL. NetworkX identifies potentially affected descendants. A failed run with downstream dependencies is high severity in this demo.
3. SQLGlot compares projected fields with both schemas. High confidence requires consistent timestamps, the same SQL on the successful run, a previously resolvable field and a current missing column matching the actual error. This establishes a compatibility break, not the identity of whoever caused it. Unsupported cases yield no cause. Reports include evidence IDs and the decision trace.
4. Reports are the durable evidence record. The temporary platform is discarded. Only run this demonstration with synthetic inputs. Masking is best effort and not a general PII filter.

## Scope

SQL checks cover simple single-table queries. The snapshot connector expects the documented format. Tests use real SQLite and simulated Gemini responses. No GCP, write tools, remediation, UI or approval workflow are included. See PROJECT_STATUS.md for remaining work.
