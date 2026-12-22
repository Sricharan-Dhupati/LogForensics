# Milestone 4 · Local human review

Phases 12 and 13 now include evidence-linked advisory options, risk, impact, offline compatibility predictions, validation and rollback, versioned JSON/Markdown packages, investigation replay and a persistent human gate. Use the README for CLI and local desk commands. No operational execution or external publication is included.

The review layer uses curated playbooks. Revisions rerun local investigation and handle impact and rollback questions with fixed checks. The server assumes one trusted operator and synthetic data. Before submission obtain independent incident tests, validate organizer-specific inputs and prepare presentation, design and usage materials.

# Milestone 3 status

Feature branch only. Frozen investigation and dashboard revision 941eeb8. The offline evaluation includes 14 snapshots, 2 SQLite runs and 6 additional generated challenges (seed 20261222) authored after the freeze. All 22 passed on the first combined run. The extra cases cover a boundary, silent violation, conflicting observations, late policy, overlapping controls and a graph cycle. These are internal checks, not independent organizer tests. Scoring checks exact labels, cause presence, component and citation existence. It cannot establish semantic accuracy on arbitrary logs.

Successful Gemini 3.1 Flash-Lite runs used synthetic evidence. The following counts exclude failed attempts with unavailable token counts.

| Case | Planner calls | Tokens |
| --- | ---: | ---: |
| 02 | 2 | 415 |
| 03 | 2 | 410 |
| 06 | 2 | 412 |
| 09 | 3 | 294 |
| 10 | 2 | 375 |

Two transient provider failures required rerunning 03 and 02. Keep the offline path available. The HTML viewer is a recorded replay. It does not operate live infrastructure. Only snapshots with prior edges offer before/after topology.

Remaining risks include arbitrary input normalization, limited single-observation joins, policy attribution, uncalibrated confidence and best-effort redaction. Confirm the organizer interface and evaluate genuinely independent incidents before claiming general performance. No submission, push, remediation or approval workflow is included.
