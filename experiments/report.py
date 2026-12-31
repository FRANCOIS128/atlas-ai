"""Rebuild summaries and a per-question ranking table offline."""

import argparse
import json
import math
from collections import Counter, defaultdict
from pathlib import Path
from statistics import fmean

from experiments.compare import OUTPUT, ROUTES, fingerprint, plan
from experiments.decision import choose
from experiments.devset import ROOT, digest, read_set
from experiments.metrics import summarize


def percentile(values, p):
    return sorted(values)[math.ceil(len(values) * p) - 1]


def aggregate(cases, rows):
    expected = Counter((label, q["id"], n) for label, q, n in plan(cases))
    if Counter((r["route"], r["id"], r["pass"]) for r in rows) != expected:
        raise ValueError("Incomplete or duplicate run")
    routes = defaultdict(list)
    for row in rows:
        routes[row["route"]].append(row)
    kinds = {case["id"]: case["kind"] for case in cases}
    return {label: _route_summary(cases, kinds, routes[label]) for label in ROUTES}


def _stage_medians(rows):
    # Missing stages have no latency sample. Missing counters count as zero.
    stages = defaultdict(list)
    for row in rows:
        for stage, ms in row["stages"].items():
            stages[stage].append(ms)
    return {key: percentile(stages[key], 0.5) for key in sorted(stages)}


def _route_summary(cases, kinds, rows):
    setup = {r["pass"]: r for r in rows if r["pass"] <= 0}
    timed = [r for r in rows if r["pass"] > 0]
    elapsed = [r["ms"] for r in timed]

    # Failed passes stay in the denominator, but their fallback hits earn no credit.
    scored = []
    by_kind = defaultdict(list)
    available = False
    for row in timed:
        if row["error"] or row["degraded"]:
            row = {**row, "ranked": []}
        else:
            available = True
        scored.append(row)
        by_kind[kinds[row["id"]]].append(row)

    negative = by_kind.pop("unanswerable", [])
    counters = {key for row in timed for key in row["counts"]}
    return {
        "samples": len(timed),
        "metrics": summarize(cases, scored) if available else None,
        "by_kind": {
            kind: summarize(cases, by_kind[kind]) if available else None for kind in sorted(by_kind)
        },
        "stage_p50": _stage_medians(timed),
        "mean_counts": {
            key: fmean(r["counts"].get(key, 0) for r in timed) for key in sorted(counters)
        },
        "negative_hits": sum(bool(r["ranked"]) for r in negative),
        "negative_candidates": sum(len(r["ranked"]) for r in negative),
        "errors": sum(bool(r["error"]) for r in timed),
        "degraded": sum(bool(r["degraded"]) for r in timed),
        "setup_failures": sum(bool(r["error"] or r["degraded"]) for r in setup.values()),
        "first": setup[-1]["ms"],
        "warmup": setup[0]["ms"],
        "p50": percentile(elapsed, 0.5),
        "p95": percentile(elapsed, 0.95),
    }


def _read_run(source):
    meta = json.loads((source / "run.json").read_bytes())
    data = source / "requests.jsonl"
    if (
        meta["fingerprint"] != fingerprint(meta["config"])
        or meta["config"]["manifest"] != digest(ROOT / "manifest.json")
        or meta["requests_sha256"] != digest(data)
    ):
        raise ValueError("Incompatible run or modified input")
    rows = [json.loads(row) for row in data.read_bytes().splitlines()]
    return meta, rows


def rankings(cases, rows):
    """Show each distinct measured outcome once, in the protocol's route order."""
    outcomes = defaultdict(set)
    for row in rows:
        if row["pass"] > 0:
            result = row["error"] or row["degraded"] or ", ".join(row["ranked"]) or "Empty"
            outcomes[row["id"], row["route"]].add(result)

    lines = [
        "| Query | Evidence | " + " | ".join(ROUTES) + " |",
        "| --- " * (2 + len(ROUTES)) + "|",
    ]
    for case in cases:
        values = [case["id"], ", ".join(case["evidence"]) or "None"]
        for label in ROUTES:
            values.append(" / ".join(sorted(outcomes[case["id"], label])))
        lines.append("| " + " | ".join(values) + " |")
    return "\n".join(lines) + "\n"


def rebuild(source, *, output=None):
    _, cases = read_set()
    meta, rows = _read_run(source)
    summary = aggregate(cases, rows)
    target = OUTPUT if output is None else output
    target.mkdir(parents=True, exist_ok=True)
    (target / "summary.json").write_text(json.dumps(summary, indent=2) + "\n")
    (target / "rankings.md").write_text(rankings(cases, rows))
    print("Configuration", meta["fingerprint"])
    for label, item in summary.items():
        print(label, item["metrics"], item["p50"], item["p95"], item["errors"], item["degraded"])
    print("Selected strategy", choose(summary))
    return summary


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("source", type=Path, nargs="?", default=OUTPUT)
    rebuild(parser.parse_args().source)
