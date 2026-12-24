"""Offline blind review. The first sheet supplies primary decisions, the second checks agreement."""

import argparse
import csv
import re
from datetime import date
from pathlib import Path

from evaluation.data import load
from evaluation.journal import read
from evaluation.metrics import claim_lines, ratio
from evaluation.protocol import digest

AXES = ("correctness", "support")
FIXED = ("id", "question", "claim", "passage", "quotes", "sources")
FIELDS = (*FIXED, *AXES, "reviewer", "date")


def cell(text):
    return "'" + text if text.lstrip().startswith(("=", "+", "-", "@")) else text


def sheets(data, meta, rows):
    questions = {q["id"]: q for q in data.cases}
    if meta["dataset"] != data.fingerprint or meta["ids"] != list(questions):
        raise ValueError("Dataset changed")
    items = {}
    seen = set()
    for row in rows:
        qid = row["query_id"]
        if (
            qid in seen
            or qid not in questions
            or any(row[key] != meta[key] for key in ("run_id", "config_id"))
        ):
            raise ValueError("Unexpected answer record")
        seen.add(qid)
        if row["status"] != "answered":
            continue
        question = questions[qid]
        sources = "\n\n".join(name + "\n" + data.manuals[name] for name in question["scope"])
        for i, (claim, marker) in enumerate(claim_lines(row["answer"])):
            key = digest([meta["dataset"], row, i])[:24]
            citations = [
                c
                for c in row["citations"]
                if marker and type(c.get("source_id")) is int and c["source_id"] == marker
            ]
            source = citations[0] if len(citations) == 1 else {}
            items[key] = {
                "id": key,
                "question": cell(question["question"]),
                "claim": cell(claim),
                "passage": cell(source.get("excerpt", "")),
                "quotes": cell("\n".join(source.get("quotes", []))),
                "sources": cell(sources),
            }
    return items


def export(data, meta, rows, path):
    items = sheets(data, meta, rows)
    path = Path(path)
    path.parent.mkdir(exist_ok=True, parents=True)
    with path.open("x", encoding="utf-8-sig", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=FIELDS)
        writer.writeheader()
        for key in sorted(items):
            writer.writerow({**items[key], "correctness": "pending", "support": "pending"})


def decisions(path, items):
    result = {axis: {} for axis in AXES}
    expected = items.copy()
    reviewers = set()
    with Path(path).open(encoding="utf-8-sig", newline="") as handle:
        reader = csv.DictReader(handle)
        if reader.fieldnames != list(FIELDS):
            raise ValueError("Changed review columns")
        for row in reader:
            key = row["id"]
            if (
                None in row
                or None in row.values()
                or expected.pop(key, None) != {k: row[k] for k in FIXED}
            ):
                raise ValueError("Duplicate or modified review record")
            for axis in AXES:
                choice = row[axis]
                if choice == "pending":
                    continue
                if choice not in ("yes", "no") or not re.fullmatch(
                    r"[A-Za-z0-9_-]{1,48}", row["reviewer"]
                ):
                    raise ValueError("Expected yes/no and a reviewer alias")
                when = date.fromisoformat(row["date"])
                if when > date.today() or when.isoformat() != row["date"]:
                    raise ValueError("Invalid decision date")
                reviewers.add(row["reviewer"].casefold())
                result[axis][key] = choice
    if expected or len(reviewers) > 1:
        raise ValueError("Expected one complete sheet per reviewer")
    return reviewers, result


def review(data, meta, rows, paths=()):
    items = sheets(data, meta, rows)
    if len(paths) > 2:
        raise ValueError("Supply at most two review sheets")
    reviewers = set()
    votes = []
    for path in paths:
        aliases, choices = decisions(path, items)
        if reviewers & aliases:
            raise ValueError("Reviewers must be independent")
        reviewers.update(aliases)
        votes.append(choices)

    def counts(answers):
        return {
            "positive": ratio(sum(v == "yes" for v in answers.values()), len(answers)),
            "coverage": ratio(len(answers), len(items)),
            "pending": len(items) - len(answers),
        }

    out = {"n": len(items)}
    for axis in AXES:
        first, second = (v.get(axis, {}) for v in (votes + [{}, {}])[:2])
        paired = first.keys() & second.keys()
        out[axis] = {
            **counts(first),
            "second": counts(second),
            "disagreement": ratio(sum(first[k] != second[k] for k in paired), len(paired)),
        }
    return out


if __name__ == "__main__":
    cli = argparse.ArgumentParser()
    cli.add_argument("folder", type=Path)
    cli.add_argument("output", type=Path)
    args = cli.parse_args()
    metadata, records = read(args.folder)
    export(load(metadata["split"]), metadata, records, args.output)
