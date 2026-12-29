# Importing incident data

Start the desk with `uv run incident-agent desk --root outputs/import-demo`. Open http://127.0.0.1:8765/ and expand **Import incident data**. Choose a file and select **Preview incidents**. Review the inferred mapping and case names. To correct an ambiguous or unfamiliar column, open **Map columns manually**, enter its exact name and preview again.

**Save and investigate** stores all candidate snapshots locally and opens the first one. Choose the others in the incident picker. Uploaded cases use local rules only. The server blocks Gemini for these cases. Review notes, normalized evidence and decisions persist in the chosen output directory. Use sanitized synthetic inputs. Masking is best effort and the desk assumes one trusted local operator.

## Two examples

- [Sorter CSV](../examples/sorter.csv) contains eight records. Run b17 succeeded with 89% valid data against a 98% minimum. An independent measurement agrees. A later threshold of 85% is excluded. Follow the arrows to dispatch and eta, request an impact revision, approve and export. Run b18 failed without enough evidence for a cause. Run b19 is skipped.
- [ETA JSONL](../examples/eta.jsonl) links a 503 at the caller to a gateway response on the same trace and endpoint. The agent still needs endpoint telemetry to explain why the gateway failed.

## Event contract

Use UTF-8 CSV with a header, JSON objects or arrays (including an events array), one JSON object per line in JSONL, or one space-separated key=value event per line in a .log file. Quote values containing spaces. The importer accepts up to 1 MiB, 2,000 records, 80 columns and 100 service/run groups. It reads flat fields. Free-form prose and nested snapshot records need conversion first.

Each row needs a timezone-aware timestamp (ts), service and run_id. A trace can supply a missing run ID. Common aliases include timestamp, app, job_id, trace_id, kind, result and threshold. Repeat the service and run ID on supporting rows. Use one row per type per group except for dependency edges.

| Type | Required evidence |
| --- | --- |
| run or request | state failed or success, or HTTP status. Include metric and value for threshold checks, trace and target for HTTP correlation. |
| metrics or measurement | Independent metric and value matching the run |
| contract, capacity, config, quota or policy | Same metric, numeric limit and operator min or max effective at measurement time |
| gateway | Matching trace, target and HTTP status |
| history or baseline | Earlier target and status, or earlier metric, value, limit and operator |
| deployment or route | Endpoint before and after a change |
| dependencies or edge | One upstream and downstream pair per row, up to 500 pairs per group |

Missing type defaults to run. A failed run or HTTP status of 400–599 becomes a candidate. A successful run needs a possible threshold violation to enter the queue. A candidate can still be inconclusive. Skipped groups include groups without a run. Multiple observations of one type are ambiguous and require splitting the input. Unknown columns are discarded. The desk derives reachability from supplied edges and does not infer dependencies from timing alone.

A stable ID identifies each normalized snapshot. Reimporting the same snapshot resumes its saved review. Changing its evidence creates a separate case. To rehearse the demo from scratch choose another output root.
