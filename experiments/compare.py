"""Run the frozen development schedule on a fresh, isolated PostgreSQL index."""

import json
import platform
import subprocess
from hashlib import sha256
from importlib import metadata
from pathlib import Path
from time import perf_counter

from fastapi import HTTPException
from sqlalchemy import text
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session

from atlas import rerank
from atlas.retrieval import DEPTH, RRF_C, Trace, retrieve
from experiments.baseline import configuration, corpus
from experiments.devset import digest, read_set

OUTPUT = Path(".cache/atlas-dev")
ROUTES = ("dense", "keyword", "rrf", "rerank", "rrf20", "rerank20")
PASSES = 3


def plan(cases):
    for phase in (-1, 0):
        for label in ROUTES:
            yield label, cases[phase + 1], phase
    for n in range(1, PASSES + 1):
        for i, q in enumerate(cases):
            offset = (i + n - 1) % len(ROUTES)
            for label in ROUTES[offset:] + ROUTES[:offset]:
                yield label, q, n


def request(index, engine, models, actor, case, label, n):
    query = index.query(case)
    trace = Trace()
    error = None
    ranked = []
    route = label.removesuffix("20")
    depth = DEPTH if route == label else 20
    start = perf_counter()
    try:
        with Session(engine, info={"actor": actor}) as db:
            hits = retrieve(db, models, query, strategy=route, depth=depth, trace=trace)
    except (HTTPException, SQLAlchemyError) as exc:
        error = type(exc).__name__ + "-" + str(getattr(exc, "status_code", "sql"))
    elapsed = (perf_counter() - start) * 1000
    if not error:
        ranked = index.ranks(hits)
        if any(r.split(":")[0] not in case["scope"] for r in ranked):
            raise ValueError("Result escaped its allowed documents")
    return {
        "route": label,
        "pass": n,
        "id": case["id"],
        "ms": round(elapsed, 5),
        "stages": {k: round(v, 5) for k, v in trace.ms.items()},
        "counts": trace.counts,
        "ranked": ranked,
        "degraded": trace.degraded,
        "error": error,
    }


def fingerprint(config):
    return sha256(json.dumps(config, sort_keys=True, separators=(",", ":")).encode()).hexdigest()


def environment(engine, models):
    with engine.connect() as db:
        versions = db.execute(
            text(
                "SELECT current_setting('server_version'), extversion FROM pg_extension WHERE extname='vector'"
            )
        ).one()
    packages = {pkg.metadata["Name"].lower(): pkg.version for pkg in metadata.distributions()}
    machine = {
        "system": platform.system(),
        "release": platform.release(),
        "arch": platform.machine(),
        "processor": platform.processor(),
        "python": platform.python_version(),
    }
    if platform.system() == "Darwin":
        for label, key in [
            ("processor", "machdep.cpu.brand_string"),
            ("memory_bytes", "hw.memsize"),
        ]:
            machine[label] = subprocess.check_output(["sysctl", "-n", key], text=True).strip()
    config = {
        **configuration(models),
        "rrf_c": RRF_C,
        "depth": DEPTH,
        "diagnostic_depth": 20,
        "routes": list(ROUTES),
        "passes": PASSES,
        "postgres": versions[0],
        "pgvector": versions[1],
        "ollama": models.request("version")["version"],
        "rerank": {
            "model": rerank.MODEL,
            "revision": rerank.REVISION,
            "sha256": rerank.FILES,
            "token_limit": rerank.TOKENS,
            "pool_and_batch": rerank.POOL,
            "threads": rerank.THREADS,
            "provider": "CPUExecutionProvider",
        },
        "packages": {
            k: packages.get(k)
            for k in ("tokenizers", "onnxruntime", "numpy", "sqlalchemy", "psycopg")
        },
        "lock": digest(Path("uv.lock")),
    }
    return {"config": config, "fingerprint": fingerprint(config), "machine": machine}


def run():
    _, cases = read_set()
    OUTPUT.mkdir(parents=True, exist_ok=True)
    with corpus() as (index, engine, models, actor):
        meta = environment(engine, models)
        with (OUTPUT / "requests.jsonl").open("w") as stream:
            for label, case, n in plan(cases):
                row = request(index, engine, models, actor, case, label, n)
                stream.write(json.dumps(row, separators=(",", ":")) + "\n")
                if label == ROUTES[-1] and (n <= 0 or case == cases[-1]):
                    stream.flush()
                    print("Pass", n, "finished")
        if environment(engine, models) != meta:
            raise ValueError("Configuration drift during measurement")
    meta["requests_sha256"] = digest(OUTPUT / "requests.jsonl")
    (OUTPUT / "run.json").write_text(json.dumps(meta, indent=2) + "\n")


if __name__ == "__main__":
    run()
