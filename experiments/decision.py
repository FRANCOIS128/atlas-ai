"""Apply v1 deployment gates without considering the depth diagnostics."""

from decimal import Decimal


def choose(summary):
    def valid(row):
        return row.get("metrics") and not any(
            row[k] for k in ("errors", "degraded", "setup_failures")
        )

    reference = summary["dense"]
    if not valid(reference):
        raise ValueError("A valid Dense reference is required")
    base = reference["metrics"]
    candidates = []
    for name in ("keyword", "rrf", "rerank"):
        item = summary.get(name, {})
        if not valid(item):
            continue
        scores = item["metrics"]

        def gain(key, scores=scores):
            return Decimal(str(scores[key])) - Decimal(str(base[key]))

        if (
            gain("recall@5") >= Decimal("0.02")
            and gain("mrr@5") >= Decimal("-0.02")
            and gain("all@5") >= 0
            and item["p95"] <= min(350, reference["p95"] + 150)
        ):
            candidates.append((-scores["recall@5"], -scores["mrr@5"], item["p95"], name))
    return min(candidates)[-1] if candidates else "dense"
