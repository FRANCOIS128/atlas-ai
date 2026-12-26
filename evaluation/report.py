"""Replay the sealed evidence without sending any question to a model."""

import argparse
import json
from pathlib import Path
from uuid import uuid4

from evaluation.blind import review
from evaluation.data import admit, load
from evaluation.evidence import inventory, seal, verify
from evaluation.journal import read, warmups
from evaluation.metrics import metrics
from evaluation.protocol import ROOT, RULES, checksum, digest, frozen, product
from evaluation.replay import replay_source
from evaluation.resources import resources
from evaluation.run import RUNS, configuration, execute

ARCHIVE = ROOT / "results" / "smoke-v1"
SUMMARY = ROOT / "summary.json"


def build(folder, labels=None, reviews=()):
    verify(folder)
    meta, rows = read(folder)
    data = load(meta["split"])
    if len(rows) != len(data.cases):
        raise ValueError("Cannot report incomplete journal")
    if labels is not None and data.split == "smoke":
        raise ValueError("Smoke records do not take a review lock")
    lock = admit(data, labels) if data.split == "holdout" else None
    config = frozen()
    ident = configuration(data, lock, config)
    if (
        config["rules"] != checksum(RULES)
        or not replay_source(product())
        or not ident.items() <= meta.items()
        or digest(ident) != meta["config_id"]
    ):
        raise ValueError("Incompatible configuration or code")
    scores = metrics(data, meta, rows)
    human = review(data, meta, rows, reviews)
    events = {}
    for path in sorted(folder.glob("[0-9]*.json")):
        body = json.loads(path.read_bytes())["body"]
        if body["kind"] == "commit":
            events[body["data"]["query_id"]] = path.name
    questions = {}
    for r in rows:
        key = r["query_id"]
        questions[key] = {
            "event": events[key],
            "model": {
                k: r[k] for k in ("status", "answer", "http", "failure", "attempt", "retry_reason")
            },
            "rules": scores["per_question"][key],
            "ms": r["ms"],
            "resources": r["resources"],
        }
    result = {
        "status": "provisional",
        "run_id": meta["run_id"],
        "config_id": meta["config_id"],
        **ident,
        "protocol": config["protocol"],
        "product": config["commit"],
        "models": config["models"],
        "inventory": checksum(inventory(folder)),
        "questions": questions,
        "rules": scores["summary"],
        "usage": resources(rows, warmups(folder)),
        "human": human,
    }
    verify(folder)
    return result


def encode(report):
    return json.dumps(report, indent=2, ensure_ascii=False, sort_keys=True, allow_nan=False) + "\n"


def describe(report):
    print(report["run_id"], report["status"], report["rules"]["statuses"])
    for name, rate in report["rules"]["rates"].items():
        print(name, rate["numerator"], "/", rate["denominator"])
    for stage, t in report["usage"]["all"]["ms"].items():
        print(stage, "n", t["n"], "p50/p95 ms", t["p50"], t["p95"])
    for axis in ("correctness", "support"):
        print(axis, "pending", report["human"][axis]["pending"])


def main(argv=None):
    cli = argparse.ArgumentParser()
    cli.add_argument("folder", nargs="?", type=Path)
    cli.add_argument("--labels", type=Path)
    cli.add_argument("--review", action="append", type=Path, default=[])
    modes = cli.add_mutually_exclusive_group()
    modes.add_argument("--check", action="store_true")
    modes.add_argument("--new-smoke", action="store_true")
    args = cli.parse_args(argv)
    if (args.check or args.new_smoke) and (args.folder or args.labels or args.review):
        cli.error("Use these modes without any other input")
    if args.new_smoke:
        name = "smoke-" + uuid4().hex
        folder = RUNS / name
        print("New smoke run", folder, flush=True)
        execute("smoke", name)
        seal(folder)
        describe(build(folder))
        return
    summary = build(args.folder or ARCHIVE, args.labels, args.review)
    if args.check:
        if encode(summary).encode() != SUMMARY.read_bytes():
            raise ValueError("Recorded summary differs from replay")
        print("Verified", SUMMARY.name)
        describe(summary)
    else:
        print(encode(summary), end="")


if __name__ == "__main__":
    main()
