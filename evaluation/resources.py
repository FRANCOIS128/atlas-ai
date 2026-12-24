"""Aggregate committed measurements. A missing counter contributes no observation."""

import math

STAGES = ("retrieval", "rerank", "generation", "first_answer", "end_to_end")
LOADS = ("chat_load_ms", "embedding_load_ms")
COUNTERS = ("prompt_tokens", "generated_tokens", "embedding_tokens")


def timings(rows, key):
    samples = []
    failures = 0
    source = "ms" if key in STAGES else "resources"
    for row in rows:
        value = row[source].get(key)
        if value is None:
            continue
        if type(value) not in (float, int) or not math.isfinite(value) or value < 0:
            raise ValueError(f"Invalid duration for {key}")
        if key == "first_answer" and row["status"] != "answered":
            raise ValueError("Non-answer has a first-answer time")
        samples.append(value)
        failures += row["failure"] is not None
    samples.sort()
    n = len(samples)
    return {
        "n": n,
        "failures": failures,
        "p50": samples[math.ceil(n * 0.5) - 1] if n else None,
        "p95": samples[math.ceil(n * 0.95) - 1] if n else None,
        "small_sample": n < 20,
    }


def tokens(rows, key):
    values = [v for row in rows if (v := row["resources"].get(key)) is not None]
    if any(type(v) is not int or v < 0 for v in values):
        raise ValueError(f"Invalid counter for {key}")
    return {"n": len(values), "sum": sum(values) if values else None}


def group(rows):
    return {
        "n": len(rows),
        "failures": sum(r["failure"] is not None for r in rows),
        "ms": {k: timings(rows, k) for k in (*STAGES, *LOADS)},
        "tokens": {k: tokens(rows, k) for k in COUNTERS},
    }


def resources(rows, warmups):
    return {
        "all": group(rows),
        "first": group([r for r in rows if r["first"]]),
        "subsequent": group([r for r in rows if not r["first"]]),
        "warmups": group(warmups),
        "cold_start": "unknown",
        "cost": None,
        "energy": None,
        "memory": None,
    }
