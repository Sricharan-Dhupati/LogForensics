# Project Status

_Last updated: 2026-12-22_

## Current phase
Phase 0 (Planning): **awaiting approval**. Next: Phase 1 (Scaffold and configuration).

## Completed
- Requirements analysis and roadmap drafted.
- `CLAUDE.md`, `ROADMAP.md`, `PROJECT_STATUS.md` drafted.

## Implementation state
**Not implemented:** all application code. Phases 1–15 are **planned** only.

## Pending
- Approve the roadmap.
- Phases 1–9 (Level 01), then 10–15.

## Files created
`CLAUDE.md`, `ROADMAP.md`, `PROJECT_STATUS.md`

## Tests run
None. No code exists.

## Known issues / open questions
- No Gemini API key yet.
- Judging weights unknown.

## Deadlines (IST)
L1: 24 Dec 11:59 PM (repo and presentation links). L2: 29 Dec 11:59 PM. Final: 5 Jan 2027.

## Architectural decisions
- One LangGraph workflow with specialised nodes; no multi-agent chat.
- Gemini behind `core/llm.py`, with a mock backend for development and tests.
- Cloud-independent read-only connectors; local synthetic data for L1.
- BM25 history search in L1; no vector database.
- CLI for L1; Streamlit for L2.

## Exact next steps
1. Save the three files in an empty project folder.
2. Create a Gemini API key.
3. Approve Phase 1.
