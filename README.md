# LogForensics

**Read-only incident investigation for data pipelines · Milestones 1–3**

LogForensics investigates a failed job or suspicious measurement, checks competing explanations against retrieved evidence, and produces a diagnosis you can replay. This branch is the Level 1 implementation for the [IIT Madras × FedEx hackathon](https://api.unstop.com/hackathons/shaastra-fedex-hackathon-2027-iit-madras-1866058).

The quickest way to see how it works is to compare two missing-column failures. In the SQLite demo, the source schema changes. In case 09, the SQL changes while the schema stays fixed. The error looks similar, but the evidence points to different causes.

[Quick start](#quick-start) · [Demo cases](#demo-cases) · [Gemini setup](#optional-gemini-planning) · [Architecture and inputs](docs/architecture.md) · [Evaluation and limits](docs/evaluation.md)

## Quick start

Use Python 3.12 and [uv](https://docs.astral.sh/uv/getting-started/installation/). Run all commands from the repository root. The initial dependency sync needs internet access unless the packages are cached. No model credentials are required for the local demo.

```sh
git clone --branch feat/milestone-3-investigation --single-branch https://github.com/Sricharan-Dhupati/LogForensics.git
cd LogForensics
uv sync --locked
uv run incident-agent demo --output outputs/schema
uv run incident-agent dashboard
```

Open **`outputs/dashboard.html`** in a browser. It is a self-contained replay of the 14 numbered snapshots. The SQLite demo writes a separate report at `outputs/schema/report.md`.

If you already cloned the repository, save your current changes before switching branches.

```sh
git fetch origin
git switch feat/milestone-3-investigation
uv sync --locked
```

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

The project ends at diagnosis and reporting. The investigator has no operational write tools. The simulator writes only to its own disposable database. The dashboard is an offline viewer. This repository includes synthetic inputs and local connectors, with no production cloud connection.

## Troubleshooting

- **Scenario unavailable** — Run from the repository root and preserve leading zeroes such as `02`.
- **Dashboard is missing** — Run the dashboard command after syncing. The generated HTML lives under the ignored outputs folder.
- **Missing key or provider error** — Verify the local environment file, model access and quota. Omit `--live` for a deterministic local run.
- **Cause withheld** — Check missing evidence, timestamps, conflicting observations and read limits. An unresolved cause can be the expected result.

The [architecture guide](docs/architecture.md) explains how to add a fixture. [PROJECT_STATUS.md](PROJECT_STATUS.md) records the tested milestone. [ROADMAP.md](ROADMAP.md) is the original planning document, including work outside this branch.
