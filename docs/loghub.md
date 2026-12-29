# Milestone 9 external log validation

## Decision

Treat raw log groups as leads for investigation only. The held-out BGL segment produced 78 false alarms for 40 correct alerts. Before proposing a change, collect independent measurements, deployment history and service ownership. Missing alerts also make this unsuitable as a sole detector.

## Before and after

The frozen importer from commit a96d6eb rejected every original file as invalid key=value input. Detection accuracy was therefore undefined. The new format readers successfully parsed all 8,000 lines. The number of groups reflects grouping by component, severity and signal across an entire file. A group is not necessarily a single incident.

| Sample | Parsed | Flagged lines | Groups with remediation withheld |
| --- | ---: | ---: | ---: |
| BGL | 2000 | 233 | 3 |
| OpenStack | 2000 | 41 | 2 |
| HDFS | 2000 | 0 | 0 |
| Spark | 2000 | 0 | 0 |

Only BGL supplies directly usable line labels in these samples. A dash means non-alert. The evaluator replaces this column with a dash before scoring. The reader ignores that field. Other samples are ingestion checks only. Zero detections do not establish that a system was healthy. We cannot score root-cause accuracy or remediation correctness on these samples.

## BGL alert results

| Segment | TP | FP | FN | TN | Precision | Recall |
| --- | ---:| ---:| ---:| ---:| ---:| ---:|
| First 1,000 lines used for development | 96 | 19 | 0 | 885 | 83.48% | 100% |
| Last 1,000 lines held out for scoring | 40 | 78 | 7 | 875 | 33.90% | 85.11% |

Development included inspecting message prefixes. The rule requires both high severity and a fault expression on BGL. The full file was used for initial format rejection before development. The second half was scored before inspecting its errors. This is a within-file split, not independent deployments or a randomized trial. Repeated templates can occur in both halves. Reserve a new sample before tuning again.

Of 78 false alarms, 54 came from an application loader error pattern labeled as non-alert. All seven misses were kernel termination messages. A severity-only comparison on the same segment flags 176 lines, 47 true and 129 false, with 26.70% precision and 100% recall. Filtering reduces noise but misses important failures.

## Reproduce

Source: [Loghub repository and research terms](https://github.com/logpai/loghub/tree/dd61d0952749ee7963bde24220d1be5ede023033). See Zhu et al., [Loghub](https://arxiv.org/abs/2008.06448), and Oliner and Stearley, [What Supercomputers Say](https://ieeexplore.ieee.org/document/4273008). Use the files for research or academic work. The collection combines operational and lab sources, including failure injection. Do not publish raw records containing identifiers.

From the project root in PowerShell, download the pinned inputs into the ignored outputs folder. Verify checksums against loghub-results.json. Run the following locally.

    $rev = "dd61d0952749ee7963bde24220d1be5ede023033"
    New-Item -ItemType Directory -Force outputs/loghub
    foreach ($name in "BGL","OpenStack","HDFS","Spark") {
        Invoke-WebRequest "https://raw.githubusercontent.com/logpai/loghub/$rev/$name/$($name)_2k.log" -OutFile "outputs/loghub/$name.log"
    }
    uv run python -m evals.loghub

The desk accepts these .log files through Import incident data. Matching is format-specific. Non-BGL timestamps assume UTC and two-digit years use Python conventions. Preview displays unmatched lines. Saved evidence retains aggregate counts, sample line numbers, normalized timestamps, a file digest and a component label. Protect the original file locally to investigate individual events. No provider calls are made for uploads.

The next integration should join a flagged line to a time-bounded, read-only source of independent evidence. Only then should the system propose a narrowly scoped intervention with validation and rollback steps.
