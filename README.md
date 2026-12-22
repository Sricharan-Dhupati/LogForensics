# incident-agent

Incident Intelligence Agentic Framework — an agent that takes one abnormal signal, works out what went wrong, where, why and what should change, then packages the answer for human approval.

**Event:** IITM FedEx SMART Center Hackathon, "Self-Healing Platform".

## Status

**Phase 1 (Scaffold and configuration) — implemented.** Project skeleton installs and passes `make test`, `make lint`, `make format`.

## Stack

- Python 3.12+, `uv`
- LangGraph — single investigation graph with specialised nodes
- Gemini (`gemini-3.8-flash`) behind `core/llm.py`, with a mock backend
- Pydantic v2 + pydantic-settings, SQLite/DuckDB, NetworkX, rank-bm25
- pytest, ruff

## Setup

```bash
make setup          # uv sync (installs runtime + dev dependencies)
```

Requires `uv`. If `make` is unavailable, run `uv sync` directly.

## Commands

| Command | Purpose |
|---|---|
| `make setup` | Install dependencies (`uv sync`) |
| `make test` | Run pytest (live LLM tests excluded) |
| `make lint` | Run ruff check |
| `make format` | Check formatting with ruff |

## Current status

This is the Phase 1 scaffold only: project layout, configuration, and a smoke test. No investigation, LLM, connector or mock logic exists yet — those belong to later phases (Phase 2: domain models and connector interface, per `ROADMAP.md`).

The Gemini API key is not configured; set `GEMINI_API_KEY` in a local `.env` (copy `.env.example`) when you're ready for live LLM calls. Mock mode runs without a key.
