"""Compare fixed historical evidence with one separate, unselected smoke run."""

import argparse
import json
from pathlib import Path
from uuid import uuid4

from evaluation.evidence import seal
from evaluation.journal import read
from evaluation.report import ARCHIVE, SUMMARY, build, encode
from evaluation.run import RUNS, execute

TRIAL = Path("reproduction/reproduction-8c99c0adfe364d279a76d95549ac86e8")
CACHE = Path(".cache/atlas-reproduction")
FIELDS = ("filename", "version_id", "line_start", "line_end", "page", "section", "block")
CHECKS = ("status", "sources", "ranks", "answer")


def observations(row):
    sources = [
        {k: c[k] for k in (*FIELDS, "source_id", "quotes", "excerpt")} for c in row["citations"]
    ]
    ranks = [{k: hit[k] for k in (*FIELDS, "text_hash")} for hit in row["ranks"]]
    return {"sources": sources, "ranks": ranks, "status": row["status"], "answer": row["answer"]}


def compare(reference, live):
    meta, rows = reference
    other, new = live
    for header, items in (reference, live):
        if (
            header["split"] != "smoke"
            or header["config_id"] != meta["config_id"]
            or header["ids"] != meta["ids"]
            or [row["query_id"] for row in items] != meta["ids"]
            or any(
                row["run_id"] != header["run_id"] or row["config_id"] != header["config_id"]
                for row in items
            )
        ):
            raise ValueError("Need complete smoke runs with the same configuration")
    if meta["run_id"] == other["run_id"]:
        raise ValueError("Choose a different run")
    questions = {}
    for old, latest in zip(rows, new, strict=True):
        a, b = observations(old), observations(latest)
        questions[old["query_id"]] = {
            "status": [a["status"], b["status"]],
            "matches": {key: a[key] == b[key] for key in CHECKS},
            "historical_sources": a["sources"],
            "new_sources": b["sources"],
        }
    return {
        "scope": "provisional smoke comparison",
        "config_id": meta["config_id"],
        "historical": meta["run_id"],
        "new": other["run_id"],
        "n": len(questions),
        "matched": {k: sum(q["matches"][k] for q in questions.values()) for k in CHECKS},
        "questions": questions,
    }


def history():
    report = build(ARCHIVE)
    if encode(report).encode() != SUMMARY.read_bytes():
        raise ValueError("Phase 6 replay differs from the tracked summary")
    return report


def replay(output):
    from scripts.replay_dev import replay_dev

    print("Historical replay only. Phase 4 development set.")
    dev = replay_dev(output / "development")
    old = history()
    (output / "smoke.json").write_text(encode(old), encoding="utf-8")
    print("Historical provisional Phase 6 smoke evidence", old["run_id"], old["rules"]["statuses"])
    store_comparison(output, comparison(TRIAL))
    return dev


def fresh():
    history()
    folder = RUNS / ("reproduction-" + uuid4().hex)
    print("New model inference on smoke only", folder, flush=True)
    execute("smoke", folder.name)
    seal(folder)
    return folder


def comparison(folder):
    old = history()
    current = build(folder)
    diff = compare(read(ARCHIVE), read(folder))
    for key, report in (("historical", old), ("new", current)):
        diff[key + "_end_to_end_ms"] = report["usage"]["all"]["ms"]["end_to_end"]
        diff[key + "_failures"] = report["usage"]["all"]["failures"]
    return diff


def store_comparison(output, diff):
    (output / "comparison.json").write_text(
        json.dumps(diff, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
    )
    print("Provisional smoke matches out of", diff["n"], diff["matched"])
    print("Failures retained", diff["new_failures"])


def main():
    cli = argparse.ArgumentParser()
    mode = cli.add_mutually_exclusive_group()
    mode.add_argument("--live", action="store_true")
    mode.add_argument("--compare", type=Path)
    args = cli.parse_args()
    folder = fresh() if args.live else args.compare
    output = CACHE / uuid4().hex
    output.mkdir(parents=True)
    if folder is None:
        replay(output)
    else:
        store_comparison(output, comparison(folder))
    print("Evidence directory", output)


if __name__ == "__main__":
    main()
