"""Rebuild summaries and a per-question ranking table offline."""

import argparse
import json
import math
from collections import Counter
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
    kinds = {q["id"]: q["kind"] for q in cases}
    result = {}
    for label in ROUTES:
        group = [r for r in rows if r["route"] == label]
        timed = [r for r in group if r["pass"] > 0]
        clean = [{**r, "ranked": [] if r["error"] or r["degraded"] else r["ranked"]} for r in timed]
        ok = any(not r["error"] and not r["degraded"] for r in timed)
        by_kind = {}
        for kind in sorted(set(kinds.values()) - {"unanswerable"}):
            subset = [r for r in clean if kinds[r["id"]] == kind]
            by_kind[kind] = summarize(cases, subset) if ok else None
        stages = {
            key: percentile([r["stages"][key] for r in timed if key in r["stages"]], 0.5)
            for key in sorted(set().union(*(r["stages"] for r in timed)))
        }
        counts = {
            key: fmean(r["counts"].get(key, 0) for r in timed)
            for key in sorted(set().union(*(r["counts"] for r in timed)))
        }
        negative = [r for r in clean if kinds[r["id"]] == "unanswerable"]
        result[label] = {
            "samples": len(timed),
            "metrics": summarize(cases, clean) if ok else None,
            "by_kind": by_kind,
            "stage_p50": stages,
            "mean_counts": counts,
            "negative_hits": sum(bool(r["ranked"]) for r in negative),
            "negative_candidates": sum(len(r["ranked"]) for r in negative),
            "errors": sum(bool(r["error"]) for r in timed),
            "degraded": sum(bool(r["degraded"]) for r in timed),
            "setup_failures": sum(
                bool(r["error"] or r["degraded"]) for r in group if r["pass"] <= 0
            ),
            "first": next(r["ms"] for r in group if r["pass"] == -1),
            "warmup": next(r["ms"] for r in group if r["pass"] == 0),
            "p50": percentile([r["ms"] for r in timed], 0.5),
            "p95": percentile([r["ms"] for r in timed], 0.95),
        }
    return result


def rebuild(source):
    _, cases = read_set()
    meta = json.loads((source / "run.json").read_bytes())
    data = source / "requests.jsonl"
    if (
        meta["fingerprint"] != fingerprint(meta["config"])
        or meta["config"]["manifest"] != digest(ROOT / "manifest.json")
        or meta["requests_sha256"] != digest(data)
    ):
        raise ValueError("Incompatible run or modified input")
    rows = [json.loads(row) for row in data.read_bytes().splitlines()]
    summary = aggregate(cases, rows)
    OUTPUT.mkdir(parents=True, exist_ok=True)
    (OUTPUT / "summary.json").write_text(json.dumps(summary, indent=2) + "\n")
    lines = [
        "| Query | Evidence | " + " | ".join(ROUTES) + " |",
        "| --- " * (2 + len(ROUTES)) + "|",
    ]
    for case in cases:
        values = [case["id"], ", ".join(case["evidence"]) or "None"]
        for label in ROUTES:
            ranked = {
                r["error"] or r["degraded"] or ", ".join(r["ranked"]) or "Empty"
                for r in rows
                if r["pass"] > 0 and r["id"] == case["id"] and r["route"] == label
            }
            values.append(" / ".join(sorted(ranked)))
        lines.append("| " + " | ".join(values) + " |")
    (OUTPUT / "rankings.md").write_text("\n".join(lines) + "\n")
    print("Configuration", meta["fingerprint"])
    for label, item in summary.items():
        print(label, item["metrics"], item["p50"], item["p95"], item["errors"], item["degraded"])
    print("Selected strategy", choose(summary))
    return summary


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("source", type=Path, nargs="?", default=OUTPUT)
    rebuild(parser.parse_args().source)
