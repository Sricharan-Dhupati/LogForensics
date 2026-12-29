# Milestone 10B · Live evidence and remediation review

The local desk can check current health for saved failed runs and raw alerts. It only contacts configured services when you click **Check live health**. It sends fixed GET requests using an operator-defined mapping. Log text, model prompts and user-supplied URLs are excluded. No model, execution or approval call is involved.

## Connect a service

1. From the repository root copy [enterprise.example.json](../enterprise.example.json) to enterprise.json. Replace every example value before enabling credentials. The top-level key must exactly match the uploaded service or raw component. Only map identifiers unique to one workload. Never map a shared component such as unknown.
2. Use trusted HTTPS origins. For GitHub Enterprise include the API base path. For a private CA set IA_ENTERPRISE_CA to the path of a trusted PEM file. Plain HTTP is limited to 127.0.0.1 for local tests. Redirects and environment proxies are disabled.
3. Inject credentials through the desk process environment from your secret manager. Do not place them in JSON, the project .env, logs or uploads. Each provider supports one authenticated base URL per process. Use separate processes for separate trust domains. Protect the working directory and mapping from untrusted writes.
4. Start the desk from that directory with `uv run incident-agent desk`. Import a current sanitized log, preview and save, then select **Check live health**. Export JSON before switching cases to retain the timestamped enterprise snapshot. Reloading a case clears that snapshot. Existing checkpoint decisions and replay remain unchanged.

| Source | Process variable | Required read access |
|---|---|---|
| [Kubernetes deployment](https://kubernetes.io/docs/concepts/workloads/controllers/deployment/) | IA_KUBE_TOKEN | Get the one named apps/v1 deployment. The pod template annotation org.opencontainers.image.revision must contain the full lowercase Git SHA. |
| [Prometheus](https://prometheus.io/docs/prometheus/latest/querying/api/) | IA_PROM_TOKEN | Query a five-minute 5xx fraction recording rule with namespace and deployment labels. Require exactly one matching series in the range 0–1. |
| [GitHub commit](https://docs.github.com/en/rest/git/commits#get-a-commit-object) | IA_GITHUB_TOKEN | Read repository contents for the annotated commit. Public repositories can be queried without credentials. |

## Decision rules

An alert older than five minutes or dated in the future receives no live lookup. Archived Loghub files therefore cannot drive live recommendations. The desk checks deployment identity and generation, replica counts, the progress deadline, the error ratio and its actual sample time, and the annotated commit identity and date.

- Missing evidence, a stale sample over 120 seconds old, conflicting timestamps, a ratio below threshold or sufficient available replicas withhold infrastructure advice.
- Elevated errors and insufficient available replicas produce a readiness recovery review. A stalled rollout changes the recommendation to rollback review. Both require a verified revision and include prerequisites, validation targets and recovery instructions.
- The default threshold is 5%. Adjust it per service. Review the actual rollout timeline, last healthy version, schema compatibility and disruption budget with the service owner. Commit existence alone cannot prove cause. A separate change process handles approval and execution.

## Verification and limits

Run `uv run python -m pytest tests/test_enterprise.py -q` for policy, connector and protected desk API checks. The implementation was also exercised in desktop and mobile Chrome using local HTTP test services and a fresh synthetic checkout alert. The public GitHub check retrieved Loghub commit dd61d0952749ee7963bde24220d1be5ede023033. Real cluster and metrics access still require operator configuration.

This is a single-operator loopback desk. Up to four sequential reads can temporarily occupy the server. Each has a three-second network inactivity timeout and a 1 MiB response limit. Requests are independent snapshots. Recheck before making any decision. Treat exports as internal because they contain resource identifiers, repository names and revision metadata.
