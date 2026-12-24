# LogForencis

Incident Intelligence Agentic Framework — an agent that takes one abnormal signal, works out what went wrong, where, why and what should change, then packages the answer for human approval.

**Event:** IITM FedEx SMART Center Hackathon, "Self-Healing Platform".

## Status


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

