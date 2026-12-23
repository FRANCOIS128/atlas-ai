"""Retrieval quality for the frozen development protocol."""

from collections import defaultdict
from statistics import fmean


def score(evidence: list[str], ranked: list[str]) -> dict[str, float] | None:
    """Keep original rank positions and credit each relevant passage once."""
    relevant = set(evidence)
    if not relevant:
        return None
    result = {}
    for k in (1, 3, 5):
        found = relevant.intersection(ranked[:k])
        result[f"recall@{k}"] = len(found) / len(relevant)
        result[f"hit@{k}"] = float(bool(found))
    result["mrr@5"] = next(
        (1 / rank for rank, item in enumerate(ranked[:5], 1) if item in relevant), 0.0
    )
    if len(relevant) > 1:
        result["all@5"] = float(result["recall@5"] == 1)
    return result


def summarize(cases: list[dict], rows: list[dict]) -> dict[str, float]:
    """Average all measured passes, omitting metrics with no eligible observations."""
    evidence = {case["id"]: case["evidence"] for case in cases}
    observations = defaultdict(list)
    for row in rows:
        scores = score(evidence[row["id"]], row["ranked"])
        if scores is not None:
            for key, value in scores.items():
                observations[key].append(value)
    return {key: fmean(values) for key, values in observations.items()}
