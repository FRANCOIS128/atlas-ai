"""Offline rules. The returned values are distinct from human judgments."""

import math
import re
from collections import Counter

from evaluation.citations import valid_citation, valid_hit

KS = (1, 3, 5)


def ratio(num, den):
    return {"numerator": num, "denominator": den, "value": num / den if den else None}


def claim_lines(text):
    lines = []
    for line in text.strip().splitlines():
        if line.strip():
            match = re.search(r"\[([0-9]{1,6})\]\s*$", line)
            lines.append(
                (line[: match.start()].strip(), int(match[1])) if match else (line.strip(), None)
            )
    return lines


def contains(text, aliases):
    for alias in aliases:
        pattern = re.escape(alias.casefold())
        if alias[0].isdigit():
            pattern = r"(?<!\d)(?<!\d\.)" + pattern
        if alias[-1].isdigit():
            pattern += r"(?!\d|\.\d)"
        if re.search(pattern, text.casefold()):
            return True
    return False


def group_scores(groups, ranks):
    scores = {}
    for k in KS:
        count = sum(bool(set(g).intersection(ranks[:k])) for g in groups)
        scores[f"recall@{k}"] = count / len(groups) if groups else None
    valid = {s for group in groups for s in group}
    scores["mrr@5"] = next((1 / i for i, s in enumerate(ranks[:5], 1) if s in valid), 0)
    return scores


def multiple(groups):
    # A single document cannot cover every group, even through alternatives.
    options = [{key.rsplit(":", 1)[0] for key in group} for group in groups]
    return bool(options) and not set.intersection(*options)


def evaluate(data, catalog, q, row):
    ranks = row["ranks"]
    keys = [r["locator"] if valid_hit(data, catalog, r) else None for r in ranks]
    citations = row["citations"]
    valid = [valid_citation(data, catalog, ranks, c) for c in citations]
    sources = [c.get("source_id") for c in citations]
    valid = [ok and sources.count(i) == 1 for ok, i in zip(valid, sources, strict=True)]
    resolved = {i for i, ok in zip(sources, valid, strict=True) if ok}
    lines = claim_lines(row["answer"]) if row["status"] == "answered" else []
    text = "\n".join(line for line, _ in lines)
    return {
        "query_id": q["id"],
        "status": row["status"],
        "answerable": q["answerable"],
        "groups": q["evidence"],
        "ranks": keys,
        "invalid_hits": keys.count(None),
        "facts": [contains(text, aliases) for aliases in q["facts"]],
        "citations": valid,
        "claims": [source in resolved for _, source in lines],
    }


def summarize(rows):
    yes = [r for r in rows if r["answerable"]]
    no = [r for r in rows if not r["answerable"]]
    retrieval = [group_scores(r["groups"], r["ranks"]) for r in yes]
    rates = {
        k: ratio(math.fsum(g[k] for g in retrieval), len(yes))
        for k in ("recall@1", "recall@3", "recall@5", "mrr@5")
    }
    multi = [g for r, g in zip(yes, retrieval, strict=True) if multiple(r["groups"])]
    rates["multi_complete"] = ratio(sum(g["recall@5"] == 1 for g in multi), len(multi))
    for key, subset, status in [
        ("coverage", rows, "answered"),
        ("answerable_coverage", yes, "answered"),
        ("correct_refusal", no, "insufficient_evidence"),
        ("false_refusal", yes, "insufficient_evidence"),
    ]:
        rates[key] = ratio(sum(r["status"] == status for r in subset), len(subset))
    for key, field in [
        ("literal_fact", "facts"),
        ("citation_integrity", "citations"),
        ("uncited", "claims"),
    ]:
        values = [v for r in rows for v in r[field]]
        numerator = values.count(False) if key == "uncited" else sum(values)
        rates[key] = ratio(numerator, len(values))
    return {
        "n": len(rows),
        "statuses": dict(Counter(r["status"] for r in rows)),
        "no_observed_ranks": sum(not r["ranks"] for r in rows),
        "empty_retrieval": sum(
            not r["ranks"] and r["status"] in {"empty_library", "insufficient_evidence"}
            for r in rows
        ),
        "invalid_hits": sum(r["invalid_hits"] for r in rows),
        "rates": rates,
    }


def metrics(data, meta, rows):
    questions = {q["id"]: q for q in data.cases}
    if list(questions) != meta["ids"] or meta["dataset"] != data.fingerprint:
        raise ValueError("Dataset mismatch")
    results = {}
    for row in rows:
        key = row["query_id"]
        if (
            key in results
            or key not in questions
            or any(row[k] != meta[k] for k in ("run_id", "config_id"))
        ):
            raise ValueError("Unexpected result identity")
        results[key] = evaluate(data, meta["catalog"], questions[key], row)
    return {
        "missing": [k for k in questions if k not in results],
        "per_question": results,
        "summary": summarize(list(results.values())),
    }


if __name__ == "__main__":
    import argparse
    import json
    from pathlib import Path

    from evaluation.data import load
    from evaluation.journal import read

    cli = argparse.ArgumentParser()
    cli.add_argument("folder", type=Path)
    meta, rows = read(cli.parse_args().folder)
    print(json.dumps(metrics(load(meta["split"]), meta, rows), indent=2))
