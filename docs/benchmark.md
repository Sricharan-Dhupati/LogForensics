# Milestone 7 benchmark

From the repository root, run `uv sync --locked`, then `uv run python -m evals.benchmark`. Add `--live` to call the configured Gemini model on three synthetic cases. Each invocation replaces `outputs/benchmarks.json`. Start `uv run incident-agent desk` and open **Benchmark results**. Select a group and filter to failures. The panel reads the latest file when reopened. The original 22-case suite remains available through `uv run python -m evals.run`.

## What the numbers mean

Five metric families each have twelve deterministic variants. These include healthy boundaries, explicit failures, silent breaches, conflicting or missing evidence, late and overlapping constraints, unrelated metrics and a dependency cycle. The benchmark supplies normalized snapshots directly to the investigator. It excludes file parsing, browser rendering and review persistence from timing. Input stress and review recovery are tested separately.

The keyword detector checks a run for failure markers. It only scores detection. The agents score detection, cause domain and metric, evidence references and required source types. A withheld cause is expected for ambiguous cases. An option counts as unsupported when its diagnosis is wrong, no cause is expected or evidence checks fail. This cannot verify the wording or operational safety of a recommendation. Root-cause accuracy covers only the 15 diagnosable cases. Reference validity checks IDs against the collected evidence. Live errors count as failed cases. Latencies use nearest rank.

## Local reference run

| Group | Passed | Precision | Recall | P95 |
| --- | --- | --- | --- | --- |
| Failure markers | 55/60 | 100% | 90% | 0.002 ms |
| Offline | 60/60 | 100% | 100% | 9.718 ms |
| Strict Gemini 3.1 Flash-Lite | 3/3 | 100% | 100% | 4,401 ms |

The baseline missed five successful runs with breached controls. Offline matched 15/15 causes with valid citations and zero unsupported proposals by the checks above. The live subset covers capacity-crossed, contract-silent and quota-conflict. Compare it only to the corresponding sample rows. Its two diagnosable causes matched. Six planning calls used one extra retry, 12 tool reads and 1,152 reported tokens. The live P95 is the slowest of three observations. No independent or organizer data was evaluated. These are regression measurements, not production accuracy estimates.

## Reliability controls

- Set `IA_STRICT=true` before starting the desk or CLI to stop live planning on an error or empty valid tool selection. Strict desk checkpoints use a separate gemini-strict directory. Local verification and the initial run read still execute. The live benchmark always enables strict planning.
- `IA_RETRIES` defaults to 2 (0–3). The client retries timeouts and HTTP 500, 502, 503 and 504 after 0.5 and 1 second by default. `IA_TIMEOUT_MS` defaults to 15000 per attempt. Retries count separately from logical model calls. Authentication and quota errors do not trigger retries.
- Optionally supply `IA_USD_PER_MILLION` as a blended USD rate per million tokens. Estimates use reported total tokens. Missing rates, unknown usage or retries leave live cost unavailable. No provider tariff is assumed.
- In a separate browser test, one attempt timed out waiting for export. A fresh strict run completed case 10, revision, approval, export, replay and resume with four planning calls, 750 tokens and zero retries. Provider availability varies.
