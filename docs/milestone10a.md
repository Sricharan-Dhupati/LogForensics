# Milestone 10A · Context-aware raw log detection

## What changed

Open Import incident data, select a sanitized UTF-8 .log file (up to 2,000 lines and 1 MiB), then preview. Adjust the window from 1 to 3,600 seconds and preview again. The default is 120 seconds. The desk lists the three highest scoring groups, the score breakdown and suppression counts. It saves up to 100 groups in descending peak score order and shows the overflow count. Split a file to investigate omitted groups. Window boundaries reset on each upload.

Drain3 learns masked patterns locally in chronological order with a 512-cluster limit. Template numbers are local to a file. Corrected errors, diagnostic fields and missing application inputs can be suppressed. Critical failures and HTTP 4xx/5xx start at 65. Other fault candidates start at 45. High severity adds 15, first occurrence 5, repetition up to 15 (10 for weak signals), and another pattern in the same component and window 15. Correlation also requires the same host where available. A line needs 60 points. Scores cap at 100 and represent heuristic priorities, not probabilities.

Consecutive flagged events with matching component, severity, signal and template within the window form a group across hosts. A group can span multiple hosts or several windows through successive events. Raw groups remain inconclusive, with remediation withheld and zero provider calls. Templates and host keys stay in memory. Saved evidence includes component names, line references and peak factors. Use sanitized inputs.

## Final evaluation

The paired test uses 47 fresh BGL windows of 2,000 records each. Both detectors parsed 92,828 of 94,000 lines. Unparsed lines count as negative predictions. The positive class is a non-dash alert tag. Tags are replaced with a dash before detection. See [machine-readable results and input hashes](compare10.json).

| Measure | M9 e3a8f1d | M10A |
|---|---:|---:|
| True positives | 3,934 | 3,934 |
| False positives | 6,824 | 41 |
| False negatives | 21 | 21 |
| True negatives | 83,221 | 90,004 |
| Precision | 36.57% | 98.97% |
| Recall | 99.47% | 99.47% |
| F1 | 53.48% | 99.22% |
| Groups saved and reviewed | 15 | 20 |
| Mean ingest and save per window | 8.54 ms | 25.54 ms |

False positives fell 99.40%. Seventeen of 21 misses were mailbox monitor messages. Repeated patterns dominate the result. One window alone contained 2,000 flagged lines grouped into one case. The benchmark measures line classification on fresh records from a familiar system. There are no ground-truth incident boundaries. M9 merged across the whole file, so fewer flagged lines can still yield more review groups.

The [first replay](compare10-first.json) at ea9e246 used 24 other BGL windows. Precision reached 60.68% and recall 99.89%. Repetition promoted informational timeouts. We used those errors to refine weak signals and recognize more recovery and invalid input messages. BGL_discovery and BGL_old in the final report are development replays. Only BGL is the new final holdout. Sampling excludes exact prior records after removing labels, but similar templates and nearby time periods can recur.

## New formats and limits

- Thunderbird parsed 2,000/2,000. All 33 flagged lines were false alarms. Repeated resolver warnings formed distinct templates that reinforced each other. There were no positive labels, so recall is undefined. Test independent symptom types and a positive-bearing sample next.
- Apache parsed 2,000/2,000. The 595 flagged lines formed 175 groups, of which 100 were reviewed and 75 explicitly omitted. No accuracy claim is possible without labels.
- M9 could not parse either new format. All saved groups in the replay passed the withheld, no-cause, no-options and zero-model-call checks.
- Desktop and mobile Chrome checks covered six raw formats, preview, saving flagged cases, hidden approval controls and the existing structured upload flow. Tests used local servers. No Gemini credentials are needed.

## Reproduce

Follow the [Loghub terms and original sample download](loghub.md) first. Keep raw data in ignored outputs. Download the [full BGL archive](https://zenodo.org/records/8196385/files/BGL.zip?download=1) and two [pinned Loghub samples](https://github.com/logpai/loghub/tree/dd61d0952749ee7963bde24220d1be5ede023033) with PowerShell.

    $rev = "dd61d0952749ee7963bde24220d1be5ede023033"
    $base = "https://raw.githubusercontent.com/logpai/loghub/$rev"
    Invoke-WebRequest "$base/Thunderbird/Thunderbird_2k.log" -OutFile outputs/thunder.log
    Invoke-WebRequest "$base/Apache/Apache_2k.log" -OutFile outputs/apache.log
    Invoke-WebRequest "https://zenodo.org/records/8196385/files/BGL.zip?download=1" -OutFile outputs/BGL.zip
    uv run --locked python -m evals.reserve
    uv run --locked python -m evals.compare10
    uv run --locked python -m pytest -q

Archive SHA-256 is D67FD82A711AEA0157A9B83175892C6EE60E384A2DDF5BC51F39118453816DA8. The selector starts at zero-based offsets 50,000 + 200,000i for discovery and 20,000 + 100,000i for final validation. It advances past previously sampled records. The evaluator imports the original M9 detector from local Git history and uses a shared upload and review pipeline for both versions. Timings include ingest and disk writes, exclude review and browser rendering, and vary by machine. Running the comparison refreshes docs/compare10.json.
