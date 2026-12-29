# Milestone 7 · Reliability and benchmarks

Run `uv run python -m evals.benchmark`, then open **Benchmark results** in the local desk. Add `--live` for the three-case strict Gemini comparison. See [benchmark methodology, measurements and retry controls](docs/benchmark.md).

# Milestone 6 · Investigate uploaded events

Start the local desk with `uv run incident-agent desk`. Open **Import incident data** and preview [sorter.csv](examples/sorter.csv). Save the two candidates and compare a confirmed silent breach with a failure whose cause remains unknown. The [input guide](docs/imports.md) describes field mapping, limits and HTTP examples. Imported data uses local rules and stays on this computer.

# Milestone 5 · Incident workspace

The local review desk streams graph events, shows dependency connections and supports separate Gemini and local review queues. The browser uses the same checkpointed workflow as the CLI. No deployment or external remediation is performed.

The provider check encountered a service error followed by access denial. Local fallback was exercised. The successful planner path is covered by a test double. Verify live access again before a demonstration.

# Milestone 4 · Local human review

Phases 12 and 13 now include evidence-linked advisory options, risk, impact, offline compatibility predictions, validation and rollback, versioned JSON/Markdown packages, investigation replay and a persistent human gate. Use the README for CLI and local desk commands. No operational execution or external publication is included.

The review layer uses curated playbooks. Revisions rerun local investigation and handle impact and rollback questions with fixed checks. The server assumes one trusted operator and synthetic data. Before submission obtain independent incident tests, validate organizer-specific inputs and prepare presentation, design and usage materials.

# Milestone 3 status

Feature branch only. Frozen investigation and dashboard revision 941eeb8. The offline evaluation includes 14 snapshots, 2 SQLite runs and 6 additional generated challenges (seed 20261222) authored after the freeze. All 22 passed on the first combined run. The extra cases cover a boundary, silent violation, conflicting observations, late policy, overlapping controls and a graph cycle. These are internal checks, not independent organizer tests. Scoring checks exact labels, cause presence, component and citation existence. It cannot establish semantic accuracy on arbitrary logs.

## Current phase

Phase 1 (Scaffold and configuration): **complete**. Next: Phase 2 (Models and connector interface) — awaits user approval.

## Completed

- Requirements analysis and roadmap drafted.
- `CLAUDE.md`, `ROADMAP.md`, `PROJECT_STATUS.md` drafted.
- Phase 1 scaffold: `pyproject.toml`, `Makefile`, `.env.example`, `.gitignore`, `README.md`, `.python-version`.
- Package layout under `src/incident_agent/` with `__init__.py` files for `core`, `connectors`, `graph`, `graph/nodes`, `retrieval`, `reporting`, `app`.
- `src/incident_agent/config.py` — pydantic-settings with `GEMINI_API_KEY` (optional), `IA_LLM`, `IA_MODEL`, `IA_SEED`, `IA_MAX_ITERATIONS`, `IA_MAX_TOOL_CALLS`.
- `tests/unit/test_config.py` — defaults, env overrides, secret masking.
- Verified: `uv run pytest` → 3 passed; `uv run ruff check .` → all checks passed; `uv run ruff format --check .` → 14 files formatted.

## Implementation state

**Implemented:** Phase 1 scaffold and configuration (`make test` / lint / format all pass on a clean clone via `.venv`).

**Not implemented:** Phases 2–15 (all application code).

## Pending

- Approve Phase 2.
- Phases 2–9 (Level 01), then 10–15.

## Files created

`CLAUDE.md`, `ROADMAP.md`, `PROJECT_STATUS.md`, `pyproject.toml`, `Makefile`, `.env.example`, `.gitignore`, `README.md`, `.python-version`, `src/incident_agent/` (+ `__init__.py`s), `config.py`, `tests/unit/test_config.py`.

## Tests run

`pytest` → 3 passed (unit/config only, so far). `ruff check` → passed. `ruff format --check` → passed.

## Known issues / open questions

- No Gemini API key yet (`make` not available in this shell; run `uv sync` / `uv run pytest` directly).
- Judging weights unknown.
- `make` is not installed on this machine; `make test` etc. run via `uv run <command>` directly.

## Deadlines (IST)

L1: 24 Dec 11:59 PM (repo and presentation links). L2: 29 Dec 11:59 PM. Final: 5 Jan 2027.

## Architectural decisions

- One LangGraph workflow with specialised nodes; no multi-agent chat.
- Gemini (`gemini-3.8-flash`) behind `core/llm.py`, with a mock backend.
- Cloud-independent read-only connectors; local synthetic data for L1.
- BM25 history search in L1; no vector database.
- CLI for L1; Streamlit for L2.

## Exact next steps

1. Get user approval for Phase 2.
2. Phase 2: domain models (`core/models.py`) and read-only connector protocol (`connectors/base.py`), plus unit tests.
