# LogForensics

## Milestone 10B · Enterprise evidence

[Configure read-only Kubernetes, Prometheus and GitHub checks](docs/milestone10b.md) for recent uploaded incidents. The desk provides conditional remediation advice and exportable evidence. Operational changes require separate approval.

## Milestone 10A · Context-aware detection

[Evaluation, limits and reproduction](docs/milestone10a.md) covers six log formats, configurable correlation, template grouping and local review. On 94,000 held-out BGL lines, false positives fell from 6,824 to 41 with unchanged recall. Thunderbird still produced 33 false positives. Raw alerts remain unverified and cannot authorize changes.

## Milestone 9 · External log evaluation

See [Loghub results and reproduction steps](docs/loghub.md). The desk reads four additional raw log formats as unverified alerts. No model calls or remediation are allowed for these groups.

## Level 2 · Review a proposed change

Extract the supplied source archive. From the extracted LogForensics directory, use Python 3.12 and uv.

```sh
uv sync --locked
uv run python -m evals.benchmark
uv run incident-agent desk --root outputs/judging
```

Open http://127.0.0.1:8765/ and select **02**. Compare the measured 720 MB with the current 512 MB limit and the previous 1024 MB limit. Open evidence E03. Request a revision with "Check downstream impact and rollback". Approve option 1 or reject the proposal. Both decisions terminate the thread. Export JSON and check that executed is false. The matching JSON, Markdown and replay are in outputs/judging/02/v2/. Select **07** for conflicting evidence. Use another root for a fresh session.

The [Level 2 guide](docs/level2.md) describes the output fields, limitations and demo. Use the submitted archive to reproduce this revision. Older published branches differ.

LogForensics investigates a local shipment pipeline and synthetic incident snapshots for the IITM FedEx SMART Center hackathon. Python 3.12 and uv are the tested setup.

## Milestone 7 · Reliability and benchmarks

Run `uv run python -m evals.benchmark`, then open **Benchmark results** in the local desk. Add `--live` for the three-case strict Gemini comparison. See [benchmark methodology, measurements and retry controls](docs/benchmark.md).

## Milestone 6 · Investigate uploaded events

Start the local desk with `uv run incident-agent desk`. Open **Import incident data** and preview [sorter.csv](examples/sorter.csv). Save the two candidates and compare a confirmed silent breach with a failure whose cause remains unknown. The [input guide](docs/imports.md) describes field mapping, limits and HTTP examples. Imported data uses local rules and stays on this computer.

## Milestone 5 · Incident workspace

Run `uv sync --locked` and `uv run incident-agent desk`, then open http://127.0.0.1:8765/. For a fresh demo, pass a new directory with `--root outputs/new-demo`.

1. **Watch the investigation.** Demo opens locally. The activity panel streams actual graph events and collapses on completion. Expand it to review this request. Opening a saved case resumes its checkpoint. The investigation trace shows the recorded investigation, including on resume.
2. **Inspect impact.** Select case 10 and click a service in the dependency view to see its suppliers and consumers. Arrows point toward consumers. Amber indicates potential impact. A missing dependency snapshot leaves impact unknown.
3. **Compare planners.** Run with Gemini explicitly starts a separate review under `<root>/gemini`. Configure the server key as described below. New Gemini investigations and revision requests can incur API usage. Resuming a saved review or recording a final decision does not call the planner. Selecting a different case returns to local mode. Reload to refresh changes from the CLI.
4. **Check the outcome.** Check tool calls, model calls and token usage. A local fallback label means model planning was incomplete. Inspect activity for the reason. Use a fresh root to retry a saved fallback. The key stays on the server.
5. **Review the evidence.** Choose a recommendation, open its evidence IDs, request a revision, then approve or reject. Compare case 07, where the desk withholds advice. Export JSON or open the revision-specific replay. Approval records a local decision only.

The desk handles one request at a time. Closing the tab does not cancel a submitted decision. Reopen the same case and planner to check the saved state before retrying.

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

The quickest way to see how it works is to compare two missing-column failures. In the SQLite demo, the source schema changes. In case 09, the SQL changes while the schema stays fixed. The error looks similar, but the evidence points to different causes.

[Quick start](#quick-start) · [Demo cases](#demo-cases) · [Gemini setup](#optional-gemini-planning) · [Architecture and inputs](docs/architecture.md) · [Evaluation and limits](docs/evaluation.md)

## Quick start

Use Python 3.12 and [uv](https://docs.astral.sh/uv/getting-started/installation/). Run all commands from the repository root. The initial dependency sync needs internet access unless the packages are cached. No model credentials are required for the local demo.

```sh
# Extract the submitted source archive first.
cd LogForensics
uv sync --locked
uv run incident-agent demo --output outputs/schema
uv run incident-agent dashboard
```

Open **`outputs/dashboard.html`** in a browser. It is a self-contained replay of the 14 numbered snapshots. The SQLite demo writes a separate report at `outputs/schema/report.md`.

## Demo cases

| Run | What to look for |
| --- | --- |
| `uv run incident-agent demo` | A disposable SQLite producer renames a field. The same SQL succeeds before the change and fails afterward. |
| `uv run incident-agent demo --healthy` | The matching execution succeeded. Triage closes the execution alert after one read. |
| `uv run incident-agent investigate 09` | The edited query references an absent field. The previous projection still resolves. |
| `uv run incident-agent investigate 03` | A job succeeded, but 42% of values were null against a 1% limit. |
| `uv run incident-agent investigate 02` | A 720 MB observation fits the previous 1,024 MB cap and exceeds the new 512 MB cap. |
| `uv run incident-agent investigate 07` | The run and independent measurement disagree. The report confirms the failure and withholds the cause. |
| `uv run incident-agent investigate 10` | Compare the old and new route and inspect the matching gateway and caller responses. |

**Dashboard walkthrough.** Select case 10, toggle **Before** and **At incident**, and click a service to inspect its downstream connections. Select **Replay** or drag the event slider. Click an evidence ID to inspect the corresponding record. Compare **Checks** with **Hypotheses**, then open **Tool trace**. The finding always describes the full investigation. The timeline selects observations, not a new diagnosis at every frame.

### Preserve separate reports

The default output folder is `outputs/`. Use different folders when comparing investigations.

```sh
uv run incident-agent investigate 02 --output outputs/02
uv run incident-agent investigate 07 --output outputs/07
```

| Artifact | Contents |
| --- | --- |
| `report.md` | Human-readable finding, evidence, hypotheses and missing information |
| `report.json` | Structured incident, causal chain, checks, confidence, citations and usage |
| `trace.jsonl` | Ordered investigation events and tool activity |
| `evidence.sqlite` | Masked observations, timestamps, sources and SHA-256 payload hashes |

Running again in the same folder replaces the report and trace. SQLite records for the same run ID are replaced. Use synthetic data only. Local reports can still contain sensitive values even with masking.

## Optional Gemini planning

Copy `.env.example` to `.env` using **one** of these commands if a local file does not already exist.

| Shell | Command |
| --- | --- |
| PowerShell | `Copy-Item .env.example .env` |
| macOS or Linux | `cp .env.example .env` |

Set `GEMINI_API_KEY` locally using [Google AI Studio](https://aistudio.google.com/apikey). Set `IA_MODEL=gemini-3.1-flash-lite` to reproduce the tested setup if that model is available to your account. The sample defaults to a different model. Keep credentials out of Git, screenshots, reports and shell history.

```sh
uv run incident-agent investigate 10 --live --output outputs/live/10
uv run incident-agent dashboard --reports outputs/live
```

The CLI uses local rules unless you pass `--live`. Live mode calls Gemini for read selection and tentative explanations. Deterministic checks decide which conclusions the report can assert. Live calls may incur charges. The dashboard uses matching saved reports by case ID and fills missing cases with local runs.

| Setting | Behavior |
| --- | --- |
| `IA_MAX_ITERATIONS` | Default 5 investigation rounds |
| `IA_MAX_TOOL_CALLS` | Default 25 read attempts |
| `IA_SEED` | Optional model seed. Identical responses are not guaranteed. |
| `IA_MODEL` | Model identifier for live planning |

If the planner raises an exception, the workflow stops calling it for that investigation. A live fallback is recorded in the trace and the CLI exits with code 2. Check the trace before counting a result as live. A null token total means usage was unavailable.

## Verify the build

```sh
uv run pytest -q
uv run ruff check .
uv run ruff format --check .
uv run python -m evals.run
```

The Milestone 3 reference run passed **73 automated tests and 22 internal evaluations**. These results cover authored scenarios and generated challenges. They do not measure accuracy on organizer-provided incidents. See [evaluation details](docs/evaluation.md) for scoring, live usage and known gaps.

## Milestone scope

| Milestone | Delivered |
| --- | --- |
| 1 | Shared Pydantic contracts, CLI, SQLite simulation, read-only connector and SQL compatibility checks |
| 2 | Bounded LangGraph investigation, metric and policy comparison, Gemini planning, evidence persistence and evaluation |
| 3 | HTTP event correlation, time cutoffs, failure handling, redaction tests, BM25 runbook lookup and interactive replay |
| 4 | Evidence-linked proposals, revision history and persistent human decisions |

The investigator has no operational write tools. The simulator writes only to its own disposable database. The dashboard is an offline viewer. This repository includes synthetic inputs and local connectors, with no production cloud connection.

## Troubleshooting

- **Scenario unavailable** — Run from the repository root and preserve leading zeroes such as `02`.
- **Dashboard is missing** — Run the dashboard command after syncing. The generated HTML lives under the ignored outputs folder.
- **Missing key or provider error** — Verify the local environment file, model access and quota. Omit `--live` for a deterministic local run.
- **Cause withheld** — Check missing evidence, timestamps, conflicting observations and read limits. An unresolved cause can be the expected result.

The [architecture guide](docs/architecture.md) explains how to add a fixture. [PROJECT_STATUS.md](PROJECT_STATUS.md) records the tested milestone. [ROADMAP.md](ROADMAP.md) is the original planning document, including work outside this branch.
