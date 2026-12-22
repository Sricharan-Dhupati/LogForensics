# Implementation Roadmap

All paths are relative to the repo root; `ia/` means `src/incident_agent/`. Library versions are resolved by `uv add` and locked in `uv.lock`.

## Schedule (IST)
| Date | Target |
|---|---|
| 22 Dec | Phases 1–4; get a Gemini API key |
| 23 Dec | Phases 5–8 |
| 24 Dec | Phase 9; submit by 6 PM (deadline 11:59 PM) |
| 25–26 Dec | Phases 10–11 |
| 27–28 Dec | Phases 12–14 |
| 29 Dec | Phase 15; submit early |
| 30 Dec–4 Jan | Final-round practice on unfamiliar incidents |

If L1 slips: keep verification, drop report polish. Do not start L2 before L1 is submitted.

## 1. Requirements analysis

**Functional:** ingest a signal; real or false alarm; domain and severity; affected components; hypotheses; evidence; timeline; dependency trace; past incidents and runbooks; root cause with causal chain, confidence and evidence; remediation with risk, impact, validation, rollback; approval package (approve/reject/send back); JSON and readable reports; traces.

**Non-functional:** read-only; masked; injection-resistant; generalises to hidden incidents; bounded cost and loops; reproducible one-command setup; auditable.

**Core components:** connectors, evidence store, masking, LLM layer, investigation graph, verifier, reporting, approval gate, eval harness.

**External services:** an LLM API. GCP only if the organisers provide access.

| Scope | Items |
|---|---|
| MVP (L1) | Phases 1–9 |
| Required for final (L2) | Phases 12, 13, 15 |
| Strengthens score | Phases 10, 11, 14 |
| Advanced, only if time | Embeddings, extra agents, live GCP connectors, API server |

**Challenges:** hidden incidents (overfitting), proving claims from evidence, injection through logs, rate limits, unknown organiser data format, sparse evidence.

## 2. Phases

Each phase ends with a commit and your approval.

---
### Phase 1: Scaffold and configuration
- **Objective:** a clean, installable project.
- **Outcome:** `make setup && make test` works on a new machine.
- **Prerequisites:** Python 3.12, uv, git.
- **Tasks:** `git init`; `uv init`; create `src/` layout; add config; Makefile; one smoke test.
- **Files:** `pyproject.toml` (dependencies, ruff, pytest); `Makefile` (setup, test, lint, demo); `ia/config.py` (settings); `.env.example` (`GEMINI_API_KEY`, `IA_MODEL`, `IA_SEED`, `IA_MAX_ITERATIONS`, `IA_MAX_TOOL_CALLS`); `.gitignore`; `README.md` (setup only); `tests/unit/test_config.py`.
- **Libraries:** pydantic-settings, pytest, ruff.
- **Decisions:** API key optional for offline tests.
- **Integration:** every later module reads `config.py`.
- **Testing:** `make lint test`.
- **Demo:** clean clone installs and passes.
- **Failure points:** package not importable; `.env` committed.
- **Done:** commands pass from a fresh clone.
- **Commit:** `chore: scaffold project`

### Phase 2: Domain models and connector interface
- **Objective:** fix the contracts.
- **Outcome:** typed Signal, Evidence, Hypothesis, Verdict, Diagnosis, InvestigationReport.
- **Prerequisites:** phase 1.
- **Tasks:** define enums (domain incl. `unknown`, severity, status); models; read-only connector protocol; tool result and error types.
- **Files:** `ia/core/models.py` (schemas); `ia/connectors/base.py` (protocol: `describe`, `fetch`, `search`); `tests/unit/test_models.py`.
- **Libraries:** pydantic.
- **Decisions:** domain is extensible; every claim has `evidence_ids`; timestamps are UTC.
- **Integration:** these types are the only data passed between modules.
- **Testing:** valid and invalid payloads.
- **Demo:** print an example report JSON.
- **Failure points:** over-modelling; naive timestamps.
- **Done:** tests pass; no write method exists.
- **Commit:** `feat: domain models and connector contract`

### Phase 3: Scenarios and fixture connectors
- **Objective:** realistic data to investigate.
- **Outcome:** schema change, permission failure, resource/configuration failure after a deployment, data-quality problem and false alarm.
- **Prerequisites:** phase 2; none from organisers; data is synthetic.
- **Tasks:** write signal, logs, metrics, config, deployment history and dependencies per scenario, including irrelevant noise; write a shared set of historical incidents; write expected answers separately; build fixture connectors; query tabular data with DuckDB.
- **Files:** `scenarios/<id>/` (source data); `scenarios/_knowledge/` (historical incidents); `evals/expected/<id>.json` (answers); `ia/connectors/fixtures.py` (readers); `tests/unit/test_connectors.py`.
- **Libraries:** duckdb, pyyaml.
- **Decisions:** same folder layout for every scenario; neutral IDs that don't reveal the answer.
- **Integration:** implements `base.py`.
- **Testing:** filtering by time and component; missing file; path traversal.
- **Demo:** list evidence sources for a scenario.
- **Failure points:** answers leaking into data; data too clean.
- **Done:** all five readable only through connectors.
- **Commit:** `feat: scenarios and fixture connectors`

### Phase 4: Evidence store, masking and trace
- **Objective:** safe, citable records.
- **Outcome:** masked evidence with stable IDs and a JSONL trace.
- **Prerequisites:** phase 2.
- **Tasks:** masker; SQLite store (content, source, time, hash); trace writer.
- **Files:** `ia/core/masking.py`; `ia/core/evidence.py`; `ia/core/trace.py`; `tests/unit/test_masking.py`, `test_evidence.py`.
- **Libraries:** detect-secrets, sqlite3 (standard library).
- **Decisions:** mask on the way in; store only masked text; consistent placeholders so correlation survives.
- **Integration:** all connector output passes through masking, then the store.
- **Testing:** planted keys, emails, tokens, phone numbers.
- **Demo:** raw line beside masked evidence.
- **Failure points:** over-masking IDs needed for diagnosis.
- **Done:** no planted secret appears in the DB or trace.
- **Commit:** `feat: evidence store, masking, tracing`

### Phase 5: LLM layer and mock
- **Objective:** one reliable way to call the model. (A structured output is a reply forced into a Pydantic schema.)
- **Outcome:** `generate(prompt_id, variables, schema)` with Gemini and mock backends (`IA_LLM=gemini|mock`).
- **Prerequisites:** phase 4. A Gemini key is needed only for live calls.
- **Tasks:** client; prompt loader; timeout, backoff, one repair retry; token accounting; response cache for development.
- **Files:** `ia/core/llm.py`; `prompts/`; `tests/unit/test_llm.py`.
- **Libraries:** google-genai, tenacity.
- **Decisions:** provider isolated in this file; low temperature; fixed seed.
- **Integration:** writes to the trace.
- **Testing:** fake timeout, 429, bad JSON; one `live` smoke test.
- **Demo:** typed object from a live call.
- **Failure points:** free-tier rate limits; unsupported schema features.
- **Done:** runs without a key in mock mode, clearly labelled; failures return a typed error, never a crash.
- **Commit:** `feat: llm layer`

### Phase 6: Walking skeleton and triage
- **Objective:** end-to-end path early. (LangGraph runs functions as graph nodes over shared state.)
- **Outcome:** signal in, triage verdict out.
- **Prerequisites:** phases 3, 5.
- **Tasks:** state; ingest, mask, triage, minimal report nodes; false-alarm routing.
- **Files:** `ia/graph/state.py`, `build.py`, `nodes/ingest.py`, `nodes/triage.py`; `prompts/triage.v1.md`.
- **Libraries:** langgraph.
- **Decisions:** triage sees a small baseline (recent metrics and alerts) so false-alarm calls cite evidence.
- **Integration:** connectors, store, LLM, trace.
- **Testing:** both routes with the fake LLM.
- **Demo:** false alarm closes; incident proceeds.
- **Failure points:** deciding from the alert text alone.
- **Done:** all scenarios route correctly in a live run.
- **Commit:** `feat: skeleton graph and triage`

### Phase 7: Investigation loop
- **Objective:** dynamic evidence gathering.
- **Outcome:** hypotheses, tool calls, assessment, timeline, dependency path.
- **Prerequisites:** phase 6.
- **Tasks:** tool registry including a basic BM25 search of historical incidents; hypothesise, plan, collect, assess nodes; NetworkX upstream/downstream walk; timeline builder; stop rules.
- **Files:** `ia/graph/tools.py`; `nodes/hypothesise.py`, `plan.py`, `collect.py`, `assess.py`; `ia/core/dependencies.py`, `timeline.py`; `ia/retrieval/history.py`; matching prompts and tests.
- **Libraries:** networkx, rank-bm25.
- **Decisions:** allow-listed tools; timeline and graph walk are plain Python; stop on support, caps or no new evidence.
- **Integration:** assess loops back to plan.
- **Testing:** loop terminates; invalid tool rejected; missing source recorded.
- **Demo:** trace showing hypotheses being ruled out.
- **Failure points:** repeated calls; context overflow; fixating on the first hypothesis.
- **Done:** every scenario gathers the relevant evidence within caps.
- **Commit:** `feat: investigation loop`

### Phase 8: Diagnosis and verification
- **Objective:** defensible root cause.
- **Outcome:** causal chain, confidence, citations, missing-evidence list.
- **Prerequisites:** phase 7.
- **Tasks:** diagnose node; ID and source checks in code; entailment check by model (does the evidence support the claim?); confidence rules.
- **Files:** `nodes/diagnose.py`, `verify.py`; `ia/core/confidence.py`; prompts; tests.
- **Libraries:** none new.
- **Decisions:** unsupported claims are downgraded to hypotheses; no support means "inconclusive".
- **Integration:** may return to the loop once for more evidence.
- **Testing:** fake citation, contradictory and missing evidence.
- **Demo:** remove a log file and watch confidence drop.
- **Failure points:** valid ID that doesn't support the claim.
- **Done:** no uncited claim reaches a report.
- **Commit:** `feat: verified diagnosis`

### Phase 9: Reports, CLI and evals (Level 01 complete)
- **Objective:** demonstrable Deliverable 01.
- **Outcome:** `make demo` produces JSON, Markdown and traces.
- **Prerequisites:** phase 8.
- **Tasks:** renderer; CLI; eval runner (detection, domain, severity, root-cause component, citation validity, tokens); add an unknown-class scenario; README; presentation (problem, architecture, one trace, safeguards, results, limits); push to GitHub; check that judges can open both links.
- **Files:** `ia/reporting/render.py`, `templates/report.md.j2`; `ia/app/cli.py`; `evals/run.py`; `tests/e2e/test_cli.py`; `ARCHITECTURE.md`.
- **Libraries:** jinja2, typer.
- **Decisions:** evals read answers; the agent cannot.
- **Integration:** full graph.
- **Testing:** e2e with fake LLM; live eval run.
- **Demo:** one incident, one false alarm, one inconclusive case.
- **Failure points:** passing only on tuned scenarios.
- **Done:** clean clone runs the demo with one command after adding the key; repo and presentation links submitted.
- **Commit:** `feat: level 1 complete` and tag `l1`

### Phase 10: Retrieval quality and runbooks
- **Objective:** make history useful without misleading the diagnosis.
- **Outcome:** better matches, plus runbooks, shown in the report.
- **Prerequisites:** phase 9.
- **Tasks:** add runbooks; improve queries and filtering; show matches and why they apply.
- **Files:** `ia/retrieval/history.py`; `scenarios/_knowledge/`; `tests/unit/test_history.py`.
- **Libraries:** none new.
- **Decisions:** history is a lead, never proof.
- **Integration:** existing history tool and report.
- **Testing:** relevant hit, no hit, misleading past incident.
- **Demo:** similar symptoms, different root cause.
- **Failure points:** copying an old root cause.
- **Done:** misleading-history test passes.
- **Commit:** `feat: retrieval quality and runbooks`

---
### Phase 11: Investigation quality and hardening
- **Objective:** survive hidden incidents.
- **Outcome:** measured accuracy on held-out cases.
- **Prerequisites:** phase 10.
- **Tasks:** more failure classes; held-out set; injection, secret and outage tests; tune from traces.
- **Files:** `scenarios/`, `evals/`, `prompts/` (new versions), `tests/integration/`.
- **Libraries:** none new.
- **Decisions:** fix general causes, never a named case.
- **Integration:** same graph.
- **Testing:** full eval, before and after.
- **Demo:** score table and a blocked injection.
- **Failure points:** prompt overfitting; quota exhaustion.
- **Done:** injection and masking tests pass; held-out results recorded honestly.
- **Commit:** `test: robustness suite`

### Phase 12: Remediation recommendations
- **Objective:** actionable, safe advice.
- **Outcome:** options with rationale, risk, impact, validation, rollback.
- **Prerequisites:** phase 11 (or 9 if time is short).
- **Tasks:** model; recommend node; rules that flag destructive actions.
- **Files:** `core/models.py`; `nodes/recommend.py`; prompt; tests.
- **Libraries:** none new.
- **Decisions:** text only, never executed; inconclusive diagnosis yields further-investigation steps.
- **Integration:** after verify.
- **Testing:** required fields; destructive flag.
- **Demo:** recommendation linked to evidence.
- **Failure points:** generic advice.
- **Done:** every option has all fields.
- **Commit:** `feat: remediation`

### Phase 13: Approval package and human gate
- **Objective:** mandatory human decision. (A checkpointer saves state so the graph can pause and resume.)
- **Outcome:** approve, reject or send back with comments.
- **Prerequisites:** phase 12.
- **Tasks:** package model; `interrupt` gate; SQLite checkpointer; CLI decision command; send-back re-enters the loop with the comment.
- **Files:** `nodes/gate.py`; `templates/approval.md.j2`; `app/cli.py`; integration test.
- **Libraries:** langgraph-checkpoint-sqlite.
- **Decisions:** decisions are logged and trigger no action.
- **Integration:** resume by incident ID.
- **Testing:** all three decisions; resume after restart.
- **Demo:** send back, re-investigate, approve.
- **Failure points:** side effects repeating when a node re-runs on resume.
- **Done:** no package is final without a decision.
- **Commit:** `feat: approval gate`

### Phase 14: Streamlit UI
- **Objective:** clear demo.
- **Outcome:** pick incident, watch stages, read evidence, decide.
- **Prerequisites:** phase 13.
- **Tasks:** incident list; report and evidence views; decision buttons.
- **Files:** `ia/app/ui.py`; `Makefile` (`ui` target).
- **Libraries:** streamlit.
- **Decisions:** UI calls the same service functions as the CLI.
- **Integration:** checkpointer and evidence store.
- **Testing:** manual checklist and a smoke test.
- **Demo:** end to end in the browser.
- **Failure points:** reruns restarting investigations.
- **Done:** full flow without the terminal.
- **Commit:** `feat: ui`

### Phase 15: Submission
- **Objective:** every deliverable present.
- **Outcome:** rehearsed, reproducible submission.
- **Prerequisites:** phase 14 (CLI demo is the fallback).
- **Tasks:** design document (max 4 pages); usage declaration from traces; sample packages and traces; licence attribution; clean-machine test; demo script and recorded backup.
- **Files:** `docs/DESIGN.md`, `docs/USAGE_DECLARATION.md`, `docs/DEMO.md`, `README.md`.
- **Libraries:** none new.
- **Decisions:** freeze model and prompt versions.
- **Integration:** declaration numbers come from traces.
- **Testing:** fresh clone plus full eval.
- **Demo:** full rehearsal.
- **Failure points:** API quota or network during the demo.
- **Done:** organiser checklist complete.
- **Commit:** `docs: submission` and tag `final`

## 3. Open uncertainties
1. Gemini API key and free-tier quota are not yet confirmed. This is the main L1 risk.
2. The organisers may still release data or a signal format; adapt it with a new connector.
3. Judging weights and the hidden-incident format are unknown.
4. Does "seed" reproducibility need more than best effort? Cached responses can support replay.

Resolved: no GCP access; synthetic data; Gemini preferred (the brief allows public models with attribution).
