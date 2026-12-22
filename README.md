# LogForensics

Milestone 1 investigates a local shipment pipeline failure for the IITM FedEx SMART Center hackathon. Python 3.12 and uv are the tested setup.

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

## Optional Gemini planner

Copy .env.example to .env, set GEMINI_API_KEY and set IA_MODEL to an accessible model supporting structured output. Never commit credentials. Run `uv run incident-agent demo --live`. The demo explicitly selects its backend via --live regardless of IA_LLM. The configured model name is a placeholder until verified with your account.

Only tool names, failure category and comparison flags enter the planner prompt in src/incident_agent/core/llm.py. Temperature is zero, IA_SEED is optional. Gemini ranks the next reads. Local rules complete missing choices and verify the final diagnosis. A provider error or unusable plan is recorded as a fallback and produces exit code 2 after report generation. Unknown token usage is null. Each invocation records model, tool counts, iterations and token totals. See uv.lock for SDK versions.

## How it works

1. The producer in app/simulator.py creates a temporary SQLite database, runs a successful query, optionally renames a field, and records the next execution result. Events use a synthetic monotonically increasing clock. The producer closes before investigation.
2. A LangGraph workflow receives the run signal. The connector opens the completed database read-only and exposes six bounded metadata lookups. The investigator never executes retrieved SQL. NetworkX identifies potentially affected descendants. A failed run with downstream dependencies is high severity in this demo.
3. SQLGlot compares projected fields with both schemas. High confidence requires consistent timestamps, the same SQL on the successful run, a previously resolvable field and a current missing column matching the actual error. This establishes a compatibility break, not the identity of whoever caused it. Unsupported cases yield no cause. Reports include evidence IDs and the decision trace.
4. Reports are the durable evidence record. The temporary platform is discarded. Only run this demonstration with synthetic inputs. Masking is best effort and not a general PII filter.

## Scope

This is a single-table SQLite demonstration, not a production connector or general SQL verifier. Tests use real SQLite and simulated Gemini responses. No GCP, write tools, remediation, UI or approval workflow are included. See PROJECT_STATUS.md for remaining work.
