# Evaluation and reproducibility

The reference is the Milestone 3 source at `698d9d4`. Investigation logic was frozen at `941eeb8` before generating the additional challenges.

## Run from the repository root

```sh
uv sync --locked
uv run pytest -q
uv run ruff check .
uv run ruff format --check .
uv run python -m evals.run
```

The evaluator runs locally with model calls disabled. It prints JSON rows and exits nonzero if any row fails. Save the result with `uv run python -m evals.run > results.json` if needed. Keep generated results out of commits.

## Reference results

| Set | Passed | What it exercises |
| --- | ---: | --- |
| Numbered snapshots | 14/14 | Policy, configuration, quality, quota, capacity, SQL, routing and ambiguous evidence |
| SQLite runs | 2/2 | Real missing-column error and healthy execution |
| Generated challenges | 6/6 | Boundary, silent violation, contradictory measurements, late policy, competing controls and dependency cycle |
| Automated tests | 73/73 | Contracts, budgets, read restrictions, redaction, unsupported evidence, provider behavior, CLI and export |

Tests and evaluation rows overlap. Do not add them to form a single accuracy score. The [challenge generator](../evals/challenge.py) uses seed 20261222. The challenges were created internally and are not a blind evaluation by an independent team.

[The scorer](../evals/run.py) compares status, domain, severity and implicated component with expected values. It checks whether a cause was appropriately asserted and verifies that cited evidence IDs exist. A valid ID alone cannot establish that a statement is true. Inspect the observation content and causal chain when reviewing results. The confidence labels are rules-based and have no calibrated probability interpretation.

## Cases and intended interpretation

| Case | Expected behavior |
| --- | --- |
| 01 | Identify the missing write permission |
| 02 | Compare current memory usage against both caps |
| 03 | Flag a data contract breach despite a successful job |
| 04 | Compare requests with the effective quota |
| 05 | Close a compliant successful run |
| 06–07 | Withhold cause when policy is missing or observations conflict |
| 08 | Identify a queue capacity violation |
| 09 | Identify changed SQL against an unchanged schema |
| 10 | Correlate a changed route with the failing HTTP request |
| 11 | Correlate a dependency error without claiming a route change |
| 12 | Withhold a cause when gateway and caller disagree |
| 13–14 | Classify matching HTTP 429 and 403 observations |

## Live planning record

Five successful Gemini 3.1 Flash-Lite runs on cases 02, 03, 06, 09 and 10 used 11 planner calls and 1,906 reported tokens in total. The [per-case log](../PROJECT_STATUS.md) excludes two failed attempts whose token counts were unavailable. These are historical measurements. No live credentials are required for the offline evaluation.

The model receives available tool names, failure categories, comparison flags and selected structured measurements for snapshot investigations. It does not receive raw SQL or complete log bodies from the planner. The CLI traces fallback explicitly. The prompt and structured schemas are in [core/llm.py](../src/incident_agent/core/llm.py), and dependency versions are in [uv.lock](../uv.lock).

## Before using unfamiliar data

Use non-sensitive synthetic samples. Redaction is best effort. Validate timezone offsets, evidence scope and dependency direction. The current verifier supports simple SQL projections, normalized numeric limits and single-request HTTP observations. It does not diagnose arbitrary distributed traces or establish the root mechanism behind every measured violation.
