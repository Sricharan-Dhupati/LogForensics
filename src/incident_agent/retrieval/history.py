"""Only local, curated training examples. Never evidence."""

import re

from rank_bm25 import BM25Okapi

GUIDES = [
    (
        "memory_mb oom allocation",
        "A previous memory alert followed a workload spike. Compare the same load against both caps before attributing a deployment.",
    ),
    (
        "null_fraction contract",
        "Check upstream null counts before and after each transformation. Compare with the contract effective at ingestion.",
    ),
    (
        "write_granted permissions",
        "Compare the executing identity with the policy in effect at the failure time.",
    ),
    (
        "quota requests_per_minute 429",
        "Check window boundaries and per-client limits before blaming the whole API.",
    ),
    (
        "schema column SQL transformation",
        "Compare the exact failing SQL against both schemas. A previous field rename may be unrelated.",
    ),
    (
        "routing dependency 503",
        "Join gateway and caller observations by trace. Check old and new endpoints separately.",
    ),
    (
        "capacity queue_depth",
        "Compare arrival rate and consumer throughput over the incident window.",
    ),
]


def tokens(text):
    return re.findall(r"[a-z0-9_]+", text.lower())


def matches(text):
    terms = tokens(text)
    keys = [tokens(key) for key, _ in GUIDES]
    scores = BM25Okapi(keys).get_scores(terms)
    return [
        f"Matched {', '.join(sorted(set(keys[i]) & set(terms)))} — {GUIDES[i][1]}"
        for i in sorted(range(len(scores)), key=lambda i: -scores[i])
        if scores[i] > 0
    ][:2]
