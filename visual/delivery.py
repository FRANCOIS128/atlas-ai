"""Recompute the recorded comparison or retain a new, separate live pair."""

import argparse
import json
from pathlib import Path
from uuid import uuid4

from visual.protocol import ROOT, decision
from visual.score import compare


def compute(folder):
    return compare(*(json.loads((folder / f"{mode}.json").read_text()) for mode in ("text", "ocr")))


def replay(folder=ROOT):
    result = compute(folder)
    if result != json.loads((folder / "comparison.json").read_text()):
        raise ValueError("Recorded summary differs from the paired outcomes")
    return result


def repeat():
    from visual.lab import create_lab
    from visual.run import execute

    folder = Path(".cache/nacre") / uuid4().hex
    folder.mkdir(parents=True)
    print("Fresh inference, results retained under", folder, flush=True)
    try:
        execute(folder / "text.json")
        execute(folder / "ocr.json", "ocr", "/visual/import", create_lab)
    except Exception as exc:
        # Retain the failed attempt without request bodies, credentials or local paths.
        failure = {
            "completed": False,
            "arm": "ocr" if (folder / "text.json").exists() else "text",
            "error": type(exc).__name__,
            "http": getattr(getattr(exc, "response", None), "status_code", None),
        }
        (folder / "failure.json").write_text(json.dumps(failure) + "\n")
        raise
    report = compute(folder)
    (folder / "comparison.json").write_text(json.dumps(report, indent=2) + "\n")
    return replay(folder)


def display(report):
    for arm in ("text", "ocr"):
        print(arm, json.dumps(report[arm]["total"], sort_keys=True))
    print("Automatic checks only. Human review pending. VLM unmeasured.")
    print("Decision for this pair:", decision(**report["gate"]))


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    choice = cli.add_mutually_exclusive_group()
    choice.add_argument("--live", action="store_true")
    choice.add_argument("--from-run", type=Path)
    args = cli.parse_args()
    if args.live:
        display(repeat())
    else:
        print("Saved evidence only. No new inference.")
        if args.from_run:
            display(replay(args.from_run))
            return
        print("Original pair")
        display(replay())
        print("Repeat attempt stopped at warm-up (HTTP 504, no measured requests).")
        print("Separate repeat after local recovery")
        display(replay(ROOT / "recheck"))
        print("The extra latency exceeded the budget on repeat. Keep OCR in the lab only.")


if __name__ == "__main__":
    main()
