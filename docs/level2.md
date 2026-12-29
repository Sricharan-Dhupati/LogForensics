# Level 2 reviewer guide

## What to inspect

- FAQ Q52–58. The graph reads snapshots or a disposable SQLite pipeline created separately by the simulator. Model choices are restricted to available read tools. Case 02 contains an instruction inside an untrusted log. Its trace warns about that text. Detection is pattern-based and incomplete. Data never authorizes a write.
- Q59–63. Each review produces approval.json, approval.md and replay.html. The supplied Package.schema.json is generated from the Python Package model. The replay covers the investigation. Open the approval files to inspect the decision and alternatives.
- Q64–65. Repeat case 02 in the desk and request a revision. Open case 07 to demonstrate withholding. Import examples/sorter.csv to investigate a successful run with a failed quality check. The sample decisions are automated demonstrations, not real operational authorization.
- Q68–73. Use README.md for setup and docs/imports.md for the flat input format. The downloadable source includes tests and the lockfile.
- Q75–78. The local benchmark covers synthetic inputs only. Inspect docs/benchmark.md for scoring definitions. The separate usage declaration identifies the measured samples.

## JSON contract

| Field | Interpretation |
| --- | --- |
| case, version | Case identifier and review revision. Use the current version when deciding. |
| status | pending, approved, rejected or withheld. A revision returns to review if supported. |
| executed | Always false. No executor exists. |
| report | Signal, classification, severity, confidence, cause, chain, checks, missing evidence, hypotheses, affected services, trace, usage and timeline. |
| report.timeline | Evidence IDs with source, observation time and masked record. IDs belong to one investigation revision. |
| options | Proposed actions. Each includes target, proposed_change, rationale, risk, impact, prediction, verification, validation, rollback and refs. Targets identify the observed service and available component. File paths require separate confirmation. |
| next_checks, response | Remaining questions and feedback after reinvestigation. |
| history | Action, one-based option, version, masked comment and UTC time. Approval selects the option in the final entry. |

Use a fresh output root for the Level 2 demo. Previously stored approvals can lack the new target and proposed change fields. Do not expose the local single-operator desk to a network. No automated approval, rollout, code patching or production validation is included.
