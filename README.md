# LogForensics

Milestone 4 investigates a local shipment pipeline and synthetic incident snapshots for the IITM FedEx SMART Center hackathon. Python 3.12 and uv are the tested setup.

## Milestone 4 · Local review desk

From the repository root use Python 3.12 and uv. The review desk runs on this computer only, for one trusted operator. Keep the server running while reviewing.

```sh
uv sync --locked
uv run incident-agent desk
```

Open http://127.0.0.1:8765/ and choose Demo for a SQLite schema failure. Compare the two proposals, open the investigation replay, and request a revision with "Check downstream impact and rollback". The graph reads the local evidence again, adds the response and pauses on version 2. Choose an option and approve or reject. Either decision ends that thread without applying changes. Case 07 demonstrates withheld recommendations. Stop the server with Ctrl+C.

### CLI equivalent

Use a fresh output root to try this example separately from the browser queue.

```sh
uv run incident-agent review 02 --root outputs/trial
uv run incident-agent decide 02 revise --version 1 --comment "Check downstream impact and rollback" --root outputs/trial
uv run incident-agent decide 02 approve --version 2 --option 1 --root outputs/trial
uv run incident-agent review 02 --root outputs/trial
```

For a live investigation set the Gemini environment variables below and use a fresh review root. Do this before opening that case in the desk.

```sh
uv run incident-agent investigate 02 --live --review-root outputs/live-review
uv run incident-agent desk --root outputs/live-review
```

An unsuccessful live plan exits before starting review. The first report is captured from the investigation. Revisions use local rules without sending reviewer text to a provider. Comments trigger impact or rollback summaries by keyword. Other requests require manual interpretation. In the demo the producer recreates disposable SQLite data on each revision.

### Review safety and files

- Each root has a SQLite LangGraph checkpoint database and one thread per scenario ID. The local file lock serializes decisions. An approval cannot be replayed. After a restart, resume using the same root and case.
- Under ROOT/CASE/vN find approval.json, approval.md and replay.html. The latest decision log retains version, selected option, time and masked feedback. Reports and checkpoints are local sensitive data. Use synthetic fixtures and trusted reviewers only. The desk has no remote authentication or authorization.
- Recommendations are deterministic domain playbooks linked to verified observations. Risk is heuristic. Access and routing changes, and untested options with several downstream services, are high risk. Remaining options are medium risk. The destructive phrase filter is defense in depth. No execution tools exist.
- Offline predictions check projected column names or observed values against previous limits. They do not establish semantic equivalence, safe deployment, current infrastructure health or future capacity. Unsupported checks are marked unverified.
- A false alarm or weak diagnosis has no approval action. Approving a proposal only records a local decision.

## Open the investigation dashboard

From the repository root run `uv sync --locked` then `uv run incident-agent dashboard`. Open outputs/dashboard.html in a browser. This offline replay uses synthetic inputs and makes no network requests. Select case 10 to compare the previous and current route, scrub through the event timestamps, click evidence IDs and review advisory runbooks. The diagnosis reflects the complete record even during playback.

To include a live planner result in an export, set GEMINI_API_KEY and IA_MODEL in your ignored .env (tested with gemini-3.1-flash-lite). Run `uv run incident-agent investigate 10 --live --output outputs/live/10`, then `uv run incident-agent dashboard --reports outputs/live`. Missing reports are generated using local rules. A reported fallback is a degraded run. Provider exceptions stop subsequent model requests for that investigation. Never share .env or real customer data.

Cases 10–14 ingest a timestamped events array instead of a metric snapshot. Each request has at most one gateway observation, baseline, route change and topology. The investigator matches trace, endpoint, service, status and time. A changed route is a lead. A gateway error alone cannot prove the server-side cause. Historical leads are ranked by BM25 over curated synthetic examples after diagnosis and never become evidence. Confidence is categorical, not a probability.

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

SQL checks cover simple single-table queries. The snapshot connector expects the documented format. Tests use real SQLite and simulated Gemini responses. No GCP access, operational write tools or automated remediation are included. See PROJECT_STATUS.md for remaining work.
